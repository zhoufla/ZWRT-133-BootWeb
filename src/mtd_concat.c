// SPDX-License-Identifier: GPL-2.0-only
#include "internal.h"
/* Concatenated UBI spans occupy a separate logical address space. A single
 * operation must never straddle a physical segment or protected gap. */
static const uint32_t parts[BW_LAYOUT_COUNT][4]={
#include "segments.inc"
};
uint32_t bw_physical(uint32_t layout,uint32_t off,uint32_t len) {
    if(layout>=BW_LAYOUT_COUNT || !len)return UINT32_MAX;
    if(off<BW_FLASH_SIZE)return len<=BW_FLASH_SIZE-off?off:UINT32_MAX;
    if(!layout)return UINT32_MAX;
    off-=BW_FLASH_SIZE;
    for(unsigned i=0;i<4;i+=2){
        uint32_t size=parts[layout][i+1];
        if(off<size)return len<=size-off?parts[layout][i]+off:UINT32_MAX;
        off-=size;
    }
    return UINT32_MAX;
}
