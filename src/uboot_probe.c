// SPDX-License-Identifier: GPL-2.0-only
/* Identify an immutable offline snapshot. A match is never an ABI or write
 * permission. The Skyworth boot prefixes are identical: compare full dumps. */
#include "internal.h"
int bw_snapshot_matches(uint32_t layout,const void *data,size_t n){
    char hash[65];
    if(!data||!bw_layout_info(layout)||n!=0x200000)return 0;
    bw_sha256(data,layout?n:BW_ERASE_SIZE,hash);
    switch(layout){
    case BW_LAYOUT_F7005:return bw_string(hash,BW_BASE_F7005_N19)||bw_string(hash,BW_BASE_F7005_N22);
    case BW_LAYOUT_SG350H:return bw_string(hash,"11076f1d21a6fb259df8e153a1e97e9de07967bfdc64c16945f637413df97a2f")
        ||bw_string(hash,"cc2a4e861c69d621592aaed5315c329edd4e13818a5c7841d198081b8fab3f3f");
    case BW_LAYOUT_D840N:return bw_string(hash,"b02b22d0f9099af45fdecc8889f77b6fac19371c4d63f5fcbe5064f69ad7b375");
    case BW_LAYOUT_D847N:return bw_string(hash,"07c479fd3a713cbcdb60cc22f808bb14b459f5ffbb0674bfa98600dd37e9e660");
    default:return 0;
    }
}
uintptr_t bw_probe_rx_hook(const uint32_t *insns,size_t count,uintptr_t base){
    size_t i,j,k;
    if(!insns||count<3)return 0;
    for(i=0;i+2<count;i++){
        uint32_t ins=insns[i];
        unsigned rn,rt;
        int blr=0;
        if((ins&0xFFC00000u)!=0xF9400000u)continue; /* ldr Xt,[Xn,#imm12] */
        rn=(ins>>5)&0x1Fu;
        rt=ins&0x1Fu;
        if((insns[i+1]&0xFF000000u)!=0xB5000000u)continue; /* cbnz Xt */
        if((insns[i+1]&0x1Fu)!=rt)continue;
        for(k=2;k<=16&&i+k<count;k++){
            if((insns[i+k]&0xFFFFFC1Fu)==0xD63F0000u&&
               ((insns[i+k]>>5)&0x1Fu)==rt){blr=1;break;}
        }
        if(!blr)continue;
        for(j=1;j<=8&&j<=i;j++){
            uint32_t a=insns[i-j];
            int64_t imm;
            uintptr_t apc,page;
            if((a&0x9F000000u)!=0x90000000u)continue; /* adrp Xn,page */
            if((a&0x1Fu)!=rn)continue;
            imm=((int64_t)((a>>5)&0x7FFFFu)<<2)|((a>>29)&3u);
            if(imm&(1ll<<20))imm-=(1ll<<21);
            apc=base+(uintptr_t)(i-j)*4u;
            page=(apc&~(uintptr_t)0xFFFull)+(uintptr_t)((uint64_t)imm<<12);
            return page+(uintptr_t)(((ins>>10)&0xFFFu)*8u);
        }
    }
    return 0;
}
