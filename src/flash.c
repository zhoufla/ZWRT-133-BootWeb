/* SPDX-License-Identifier: GPL-2.0-only */
#include "internal.h"
static void kick(const struct bw_port *p) {if(p->watchdog)p->watchdog(p->context);}
static void progress(const struct bw_port *p,const char *s,uint32_t n,uint32_t total) {
    kick(p);if(p->progress)p->progress(p->context,s,n,total);
}
static int hash_flash(const struct bw_port *p,uint32_t off,uint32_t n,uint8_t *scratch,char hash[65]) {
    struct bw_hash s;bw_hash_init(&s);
    while(n) {
        uint32_t z=n>BW_ERASE_SIZE?BW_ERASE_SIZE:n;
        kick(p);if(p->read(p->context,off,scratch,z))return -1;
        bw_hash_add(&s,scratch,z);off+=z;n-=z;
    }
    bw_hash_end(&s,hash);return 0;
}
struct region {uint32_t offset,size;};
/* Everything that must survive a flash operation. F7005 keeps one contiguous
 * boot range: u-boot, the env erase window, others (including bootweb) and the
 * stock parameter tags below 0x700000. Nothing there is writable through a
 * package. New models can extend this table. */
#include "geometry.inc"
static unsigned protected_add(struct region r[6],unsigned n,uint32_t off,uint32_t sz) {
    if(!sz)return n;
    if(n && r[n-1].offset+r[n-1].size==off){r[n-1].size+=sz;return n;}
    if(n<6){r[n++]=(struct region){off,sz};return n;}
    r[0]=(struct region){0,BW_FLASH_SIZE};return 1;
}
static unsigned protected_regions(uint32_t layout,uint32_t kind,struct region r[6]) {
    const struct bw_layout_info *li=bw_layout_info(layout);
    unsigned n=0;
    for(unsigned i=0;bw_parts[layout][i].name;i++){
        const struct bw_partition *v=&bw_parts[layout][i];
        if(!v->ro)continue;
        if(kind==BW_BOOTWEB && li && li->slot_size &&
           li->slot_offset>=v->start &&
           (uint64_t)li->slot_offset+li->slot_size<=(uint64_t)v->start+v->size) {
            uint32_t pre=li->slot_offset-v->start;
            uint32_t post=(v->start+v->size)-(li->slot_offset+li->slot_size);
            n=protected_add(r,n,v->start,pre);
            n=protected_add(r,n,li->slot_offset+li->slot_size,post);
            continue;
        }
        n=protected_add(r,n,v->start,v->size);
    }
    return n;
}
static int protected_hash(const struct bw_port *p,uint32_t layout,uint32_t kind,uint8_t *scratch,char out[6][65]) {
    struct region r[6];unsigned i,count=protected_regions(layout,kind,r);
    for(i=0;i<count;i++)if(hash_flash(p,r[i].offset,r[i].size,scratch,out[i]))return -1;
    return 0;
}
/* The bad-block table can change after preflight. Always query the physical
 * byte offset immediately before an operation, and retain live discoveries so
 * erase/write/readback all use the same logical-to-physical mapping. */
static int live_bad(const struct bw_port *p,uint32_t layout,uint32_t off,uint8_t *bad) {
    int b;
    kick(p);b=p->is_bad(p->context,bw_physical(layout,off,BW_ERASE_SIZE));
    if(b<0||b>1)return -1;
    if(b)bad[off/BW_ERASE_SIZE]=1;
    return b;
}
static int enough_good_blocks(const struct bw_span *s,const uint8_t *bad,size_t done) {
    uint32_t off,available=0;
    for(off=s->offset+(uint32_t)(done/BW_ERASE_SIZE)*BW_ERASE_SIZE;
        off<s->offset+s->capacity;off+=BW_ERASE_SIZE)
        if(!bad[off/BW_ERASE_SIZE])available+=BW_ERASE_SIZE;
    return (size_t)s->length-done<=available;
}
static int allowed(uint32_t kind,const struct bw_span *s,uint32_t off,uint32_t n,const struct bw_layout_info *li) {
    struct region r[6];unsigned i,count;
    if(!n||off<s->offset||off>s->offset+s->capacity||n>s->offset+s->capacity-off)return 0;
    if(kind==BW_BOOTWEB){
        if(!li->slot_size||s->offset!=li->slot_offset||s->capacity!=li->slot_size)return 0;
        return off>=li->slot_offset&&off<=li->slot_offset+li->slot_size&&n<=li->slot_offset+li->slot_size-off;
    }
    /* Defense in depth, independent of the validated target table. */
    if(off>=BW_FLASH_SIZE){
        if(s->offset!=li->root_offset||s->capacity!=li->root_capacity)return 0;
        if(n==s->capacity)return 1; /* each block checked before mutation */
        off=bw_physical(li->layout,off,n);
    }
    if(off<li->write_floor||(uint64_t)off+n>BW_FLASH_SIZE)return 0;
    count=protected_regions(li->layout,kind,r);
    for(i=0;i<count;i++)
        if(off<r[i].offset+r[i].size&&r[i].offset<off+n)return 0;
    return 1;
}
int bw_execute(const void *v,size_t n,const char *base,uint32_t layout,const struct bw_port *p,
               void *work,size_t work_bytes,void *ubi_work,size_t ubi_work_bytes,
               char error[BW_ERROR_SIZE]) {
    const uint8_t *data=v;uint8_t *scratch=work,bad[2*BW_FLASH_SIZE/BW_ERASE_SIZE];
    struct bw_result r;char before[6][65]={{0}},after[6][65]={{0}},actual[65];
    char generated_sha[65]={0};struct bw_ubi_plan ubi_plan;unsigned i;
    const struct bw_layout_info *li=bw_layout_info(layout);
    (void)ubi_work;(void)ubi_work_bytes;
    if(!error)return -1;error[0]=0;
#if !defined(BW_TEST_BASE) && !(defined(BW_VENDOR_WRITE_ENABLE) && BW_VENDOR_WRITE_ENABLE)
    return bw_fail(error,"offline release: hardware writes locked");
#endif
    if(!p||!scratch||work_bytes<BW_ERASE_SIZE||!p->is_bad||!p->read||!p->erase||!p->write_page)
        return bw_fail(error,"incomplete verified NAND adapter/scratch");
    if((p->capabilities&BW_REQUIRED)!=BW_REQUIRED)return bw_fail(error,"RAM/network/ECC/backup evidence gates are locked");
    if(!li)return bw_fail(error,"unsupported partition layout id");
    if(!(p->capabilities&BW_CAP_NATIVE_LAYOUT))
        return bw_fail(error,"native layout gate is locked");
    if(bw_validate_runtime(data,n,layout,&r,error))return -1;
    if(r.root_generated) {
        size_t generated=0;
        /* The UBI stream is generated PEB by PEB during the write phase; the
         * root stays in the upload buffer and no second full image is needed,
         * so the package limit is the upload buffer itself. */
        if(bw_ubi_plan_init(&ubi_plan,data+r.root_source_offset,
                            (size_t)r.root_source_length,
                            li->root_capacity/BW_ERASE_SIZE,&generated,error))return -1;
        if(generated>li->root_capacity)return bw_fail(error,"generated UBI exceeds root partition");
        r.writes[0].data_offset=0;r.writes[0].length=generated;
    }
    if(r.kind==BW_UBOOT&&(p->capabilities&(BW_CAP_SERIAL_RESCUE|BW_CAP_BOOT_CONTAINER))!=
       (BW_CAP_SERIAL_RESCUE|BW_CAP_BOOT_CONTAINER))return bw_fail(error,"serial rescue/vendor boot-container gates are locked");
    if(r.kind==BW_UBOOT&&(!p->verify_boot||p->verify_boot(p->context,data+r.writes[0].data_offset,(size_t)r.writes[0].length)))
        return bw_fail(error,"target U-Boot BTL/container verification is missing/failed");
    progress(p,"preflight",0,r.count);
    /* The web client and CONTROL cannot choose this fingerprint. */
    if(hash_flash(p,li->base_offset,li->base_size,scratch,actual)||!bw_string(actual,base))
        return bw_fail(error,"installed code fingerprint differs from adapted base");
    if(protected_hash(p,layout,r.kind,scratch,before))return bw_fail(error,"cannot snapshot protected regions with ECC");
    bw_zero(bad,sizeof(bad));
    /* ALL images must fit the available GOOD blocks before ANY erase. */
    for(i=0;i<r.count;i++) {
        const struct bw_span *s=&r.writes[i];uint32_t off,available=0;
        if(r.kind==BW_BOOTWEB){
            if(!(p->capabilities&BW_CAP_SELF_WRITE))
                return bw_fail(error,"bootweb self-update writes are disabled for this phase");
        } else {
            if(li->root_capacity&&s->offset==li->root_offset&&!(p->capabilities&BW_CAP_ROOT_WRITE))
                return bw_fail(error,"root partition writes are disabled for this phase");
            /* FULL mode's kernel span is covered by BW_CAP_ROOT_WRITE. */
            if(layout!=BW_LAYOUT_F7005&&s->offset==li->kernel_offset&&
               !(p->capabilities&BW_CAP_KERNEL_WRITE))
                return bw_fail(error,"kernel1 writes are disabled for this phase");
        }
        if(!allowed(r.kind,s,s->offset,s->capacity,li))return bw_fail(error,"protected/overflowing target rejected");
        for(off=s->offset;off<s->offset+s->capacity;off+=BW_ERASE_SIZE) {
            int b;kick(p);b=p->is_bad(p->context,bw_physical(layout,off,BW_ERASE_SIZE));
            if(b<0||b>1)return bw_fail(error,"bad-block query failed");
            if(r.kind==BW_BOOTWEB&&b)return bw_fail(error,"bad block in fixed bootweb slot");
            bad[off/BW_ERASE_SIZE]=(uint8_t)b;if(!b)available+=BW_ERASE_SIZE;
        }
        if(s->length>available)return bw_fail(error,"not enough good NAND blocks in fixed partition");
    }
    for(i=0;i<r.count;i++) {
        const struct bw_span *s=&r.writes[i];uint32_t off,page;size_t done=0;struct bw_hash h;
        int stream=(i==0&&r.root_generated);
        const char *expect=s->sha256;
        progress(p,"erase",0,s->capacity);
        for(off=s->offset;off<s->offset+s->capacity;off+=BW_ERASE_SIZE) {
            int b=live_bad(p,layout,off,bad);
            if(b<0) {bw_fail(error,"bad-block query failed before erase");goto audit;}
            if(r.kind==BW_BOOTWEB&&b) {bw_fail(error,"bad block in fixed bootweb slot");goto audit;}
            if(!b) {
                if(!allowed(r.kind,s,off,BW_ERASE_SIZE,li)||p->erase(p->context,bw_physical(layout,off,BW_ERASE_SIZE))) {
                    if(r.kind==BW_BOOTWEB) {bw_fail(error,"bootweb slot erase failed");goto audit;}
                    /* A failed erase is NOT proof of a bad block. Skip it only
                     * if a fresh driver query now reports it as bad. */
                    b=live_bad(p,layout,off,bad);
                    if(b<0) {bw_fail(error,"bad-block query failed after erase error");goto audit;}
                    if(!b) {bw_fail(error,"NAND erase failed; block is not marked bad");goto audit;}
                }
            }
            if(b&&!enough_good_blocks(s,bad,0)) {
                bw_fail(error,"new bad blocks leave insufficient good NAND capacity");goto audit;
            }
            progress(p,"erase",off-s->offset+BW_ERASE_SIZE,s->capacity);
        }
        progress(p,"write",0,(uint32_t)s->length);
        if(stream)bw_hash_init(&h); /* expected digest of the generated stream */
        for(off=s->offset;off<s->offset+s->capacity&&done<s->length;off+=BW_ERASE_SIZE) {
            int b=live_bad(p,layout,off,bad);
            if(b<0) {bw_fail(error,"bad-block query failed before write");goto audit;}
            if(r.kind==BW_BOOTWEB&&b) {bw_fail(error,"bad block in fixed bootweb slot");goto audit;}
            if(b) {
                if(!enough_good_blocks(s,bad,done)) {
                    bw_fail(error,"new bad blocks leave insufficient good NAND capacity");goto audit;
                }
                continue;
            }
            if(stream) {
                bw_ubi_plan_peb(&ubi_plan,(uint32_t)(done/BW_ERASE_SIZE),scratch);
                bw_hash_add(&h,scratch,BW_ERASE_SIZE);
            }
            for(page=0;page<BW_ERASE_SIZE&&done<s->length;page+=BW_PAGE_SIZE) {
                size_t z=(size_t)s->length-done,j;const uint8_t *src;
                if(z>BW_PAGE_SIZE)z=BW_PAGE_SIZE;
                if(stream)src=scratch+page;
                else {
                    for(j=0;j<BW_PAGE_SIZE;j++)scratch[j]=0xff;
                    bw_copy(scratch,data+s->data_offset+done,z);src=scratch;
                }
                kick(p);
                if(!allowed(r.kind,s,off+page,BW_PAGE_SIZE,li)||p->write_page(p->context,bw_physical(layout,off+page,BW_PAGE_SIZE),src)) {
                    bw_fail(error,"NAND page write failed; manual recovery required");goto audit;
                }
                done+=z;
            }
            progress(p,"write",(uint32_t)done,(uint32_t)s->length);
        }
        if(stream) {bw_hash_end(&h,generated_sha);expect=generated_sha;}
        bw_hash_init(&h);done=0;
        for(off=s->offset;off<s->offset+s->capacity&&done<s->length;off+=BW_ERASE_SIZE) {
            size_t z=(size_t)s->length-done;if(z>BW_ERASE_SIZE)z=BW_ERASE_SIZE;
            if(bad[off/BW_ERASE_SIZE])continue;kick(p);
            if(p->read(p->context,bw_physical(layout,off,z),scratch,z)) {bw_fail(error,"NAND readback/ECC failed");goto audit;}
            bw_hash_add(&h,scratch,z);done+=z;
            progress(p,"verify",(uint32_t)done,(uint32_t)s->length);
        }
        bw_hash_end(&h,actual);
        if(!bw_string(actual,expect)) {bw_fail(error,"NAND readback SHA256 mismatch");goto audit;}
    }
audit:
    /* Attempt this even after an erase/write/readback error. A failed update
     * must not silently skip the protected-region check. No further writes. */
    if(protected_hash(p,layout,r.kind,scratch,after)||!bw_equal(before,after,sizeof(before)))
        return bw_fail(error,"protected region hash changed/read failed; NOT success");
    if(error[0])return -1;
    progress(p,"complete",r.count,r.count);return 0;
}
