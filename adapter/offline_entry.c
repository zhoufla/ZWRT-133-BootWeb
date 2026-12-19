/* SPDX-License-Identifier: GPL-2.0-only */
#include "platform.h"
extern unsigned char __bss_start[],__bss_end[];
/* Shared with adapter/vendor_ram.c for pre-reset cleanup. */
void bw_led_off(void);
void bw_led_restore(void);
/* Lives in .data (a non-zero initialiser keeps it out of BSS), so the wipe
 * below cannot clear the value captured on the first instructions. */
uintptr_t bw_entry_x18 = 1;
/* Also in .data for the same reason. bootm's state machine calls the OS boot
 * function once per requested state: BOOTM_STATE_OS_PREP, then
 * BOOTM_STATE_OS_FAKE_GO (compiled only with CONFIG_TRACE), then
 * BOOTM_STATE_OS_GO. Every other boot function (do_bootm_linux etc.) starts
 * with `if (flag != BOOTM_STATE_OS_GO) return 0;`, but do_bootm_standalone()
 * in v2021.01 ignores flag and calls the entry unconditionally. Measured on
 * this board: two entries per `bootm` (PREP + GO; CONFIG_TRACE is off, else it
 * would be three). serve mode never returns, so only the Reset-gate path
 * showed the duplicate (two 3 s waits, two probe dumps).
 * 1 = image not entered yet, 2 = already entered once since it was loaded;
 * U-Boot does not reload the image between the calls, so .data persists. */
uintptr_t bw_entry_stage = 1;
void *memcpy(void *dst,const void *src,size_t n) {unsigned char *d=dst;const unsigned char *s=src;while(n--)*d++=*s++;return dst;}
void *memset(void *dst,int value,size_t n) {unsigned char *d=dst;while(n--)*d++=(unsigned char)value;return dst;}
void *memmove(void *dst,const void *src,size_t n) {
    unsigned char *d=dst;const unsigned char *s=src;size_t i;
    if((uintptr_t)d<(uintptr_t)s)for(i=0;i<n;i++)d[i]=s[i];else while(n){n--;d[n]=s[n];}return dst;
}
int memcmp(const void *a,const void *b,size_t n) {
    const unsigned char *x=a,*y=b;size_t i;for(i=0;i<n;i++)if(x[i]!=y[i])return x[i]-y[i];return 0;
}
size_t strlen(const char *s) {size_t n=0;while(s[n])n++;return n;}
int strcmp(const char *a,const char *b) {while(*a&&*a==*b){a++;b++;}return (unsigned char)*a-(unsigned char)*b;}
int strncmp(const char *a,const char *b,size_t n) {while(n&&*a&&*a==*b){a++;b++;n--;}return n?(unsigned char)*a-(unsigned char)*b:0;}
int atoi(const char *s) {
    int sign=1;uint32_t v=0;
    while(*s==' '||*s=='\t'||*s=='\r'||*s=='\n')s++;
    if(*s=='-'||*s=='+'){if(*s=='-')sign=-1;s++;}
    while(*s>='0'&&*s<='9'){uint32_t d=(uint32_t)(*s++-'0');if(v>(2147483647u-d)/10)return sign>0?2147483647:-2147483647;v=v*10+d;}
    return sign*(int)v;
}
/* No MMIO or legacy GPIO accesses before platform verification. */
__attribute__((section(".text.entry")))
int bootweb_standalone(int argc,char *const argv[]) {
    struct bw_platform platform;
    memset(&platform,0,sizeof platform);
    platform.layout=BW_OFFLINE_BOARD;
    if(!bw_layout_info(platform.layout) || bw_vendor_attach(&platform,argc,argv))return 1;
    if(platform.layout!=BW_OFFLINE_BOARD)return 1;
    platform.nand.capabilities=0;
    platform.reboot=0;
    return bw_serve(&platform);
}
