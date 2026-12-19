/* SPDX-License-Identifier: GPL-2.0-only */
#include "internal.h"
#include "boards.inc"
const struct bw_layout_info *bw_layout_info(uint32_t layout) {
#ifdef BW_OFFLINE_BOARD
    if(layout!=BW_OFFLINE_BOARD)return 0;
#endif
    return layout < BW_LAYOUT_COUNT ? &table[layout] : 0;
}
const char *bw_layout_base(uint32_t layout) {
#ifdef BW_OFFLINE_BOARD
    if(layout!=BW_OFFLINE_BOARD)return 0;
#endif
    return layout < BW_LAYOUT_COUNT ? table[layout].base_sha256 : 0;
}
/* One F7005 image covers the two U-Boot builds seen in the field. The compiled
 * BW_BASE_F7005 is included as well so test builds and future per-board builds
 * keep working without a second table. */
static const char *const f7005_known_bases[] = {
    BW_BASE_F7005_N19, BW_BASE_F7005_N22, BW_BASE_F7005, 0
};
static const char *const sg350h_known_bases[] = {BW_BASE_SG350H, 0};
int bw_base_known(uint32_t layout, const char *base) {
    unsigned i;
    if (!base || !bw_hex64(base)) return 0;
    if (layout == BW_LAYOUT_F7005) {
        for (i = 0; f7005_known_bases[i]; i++)
            if (f7005_known_bases[i][0] && bw_string(base, f7005_known_bases[i]))
                return 1;
        return 0;
    }
    if (layout == BW_LAYOUT_SG350H) {
        for (i = 0; sg350h_known_bases[i]; i++)
            if (sg350h_known_bases[i][0] && bw_string(base, sg350h_known_bases[i]))
                return 1;
        return 0;
    }
    {
        const struct bw_layout_info *li = bw_layout_info(layout);
        return li && li->base_sha256[0] && bw_string(base, li->base_sha256);
    }
}
