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
