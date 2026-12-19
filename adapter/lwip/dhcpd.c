// SPDX-License-Identifier: GPL-2.0-only
/* Isolated recovery cable only. Never route or advertise a default gateway. */
#include "lwip/udp.h"
#include "lwip/sys.h"
#include "internal.h"
struct lease { uint8_t mac[6]; uint32_t since, duration; };
static struct lease pool[11];
static void offer(void *arg,struct udp_pcb *pcb,struct pbuf *p,const ip_addr_t *src,u16_t port){
    uint8_t b[576],reply[300]={0},type=0,requested=0;
    const uint8_t server[]={192,168,9,1},cookie[]={99,130,83,99};
    size_t n=p->tot_len,i=240;
    int slot=-1,end=0;
    uint32_t now=sys_now();
    (void)arg;(void)src;
    if(port!=68||n<244||n>sizeof b||pbuf_copy_partial(p,b,n,0)!=n)goto done;
    if(b[0]!=1||b[1]!=1||b[2]!=6||b[3]||bw_be32(b+24)||!bw_equal(b+236,cookie,4))goto done;
    while(i<n){
        unsigned key=b[i++],len;
        if(key==255){end=1;break;}
        if(!key)continue;
        if(i==n)goto done;
        len=b[i++];
        if(len>n-i)goto done;
        if(key==53){if(type||len!=1)goto done;type=b[i];}
        if(key==54&&(len!=4||!bw_equal(b+i,server,4)))goto done;
        if(key==50){
            if(len!=4||!bw_equal(b+i,server,3)||requested)goto done;
            requested=b[i+3];
            if(requested<100||requested>110)goto done;
        }
        i+=len;
    }
    if(!end||(type!=1&&type!=3))goto done;
    for(i=0;i<11;i++){
        if(now-pool[i].since>=pool[i].duration){if(slot<0)slot=(int)i;}
        else if(bw_equal(pool[i].mac,b+28,6)){slot=(int)i;break;}
    }
    if(slot<0)goto done;
    if(type==3){
        if(!requested&&bw_equal(b+12,server,3))requested=b[15];
        if(requested!=100+slot)goto done;
    }
    pool[slot].since=now;pool[slot].duration=type==1?30000:600000;
    bw_copy(pool[slot].mac,b+28,6);
    bw_copy(reply,b,12);reply[0]=2;
    bw_copy(reply+16,server,3);reply[19]=(uint8_t)(100+slot);
    bw_copy(reply+28,b+28,6);bw_copy(reply+236,cookie,4);
    uint8_t opts[]={53,1,type==1?2:5,54,4,192,168,9,1,51,4,0,0,2,88,1,4,255,255,255,0,255};
    bw_copy(reply+240,opts,sizeof opts);
    struct pbuf *q=pbuf_alloc(PBUF_TRANSPORT,sizeof reply,PBUF_RAM);
    if(q){
        if(pbuf_take(q,reply,sizeof reply)==ERR_OK)udp_sendto(pcb,q,IP_ADDR_BROADCAST,68);
        pbuf_free(q);
    }
done:
    pbuf_free(p);
}
int bw_dhcp_start(void){
    struct udp_pcb *pcb=udp_new();
    if(!pcb)return -1;
    if(udp_bind(pcb,IP_ADDR_ANY,67)!=ERR_OK){udp_remove(pcb);return -1;}
    bw_zero(pool,sizeof pool);udp_recv(pcb,offer,0);return 0;
}
