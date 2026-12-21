/* Each nibble is Auto (0) or one distinct voice (1..7), low slot first.
 * Order by manual count, numeric slot mask, then lexicographic permutation.
 * These routines run only at pattern boundaries. No lookup table in RAM.
 */
typedef unsigned int u32;
static const u32 base[8] = {0,1,50,932,8282,37682,90602,125882};
static const unsigned short permutations[8] = {1,7,42,210,840,2520,5040,5040};
static const unsigned char choose[7][8] = {
    {1}, {1,1}, {1,2,1}, {1,3,3,1}, {1,4,6,4,1},
    {1,5,10,10,5,1}, {1,6,15,20,15,6,1}
};

u32 va_rank(u32 row) {
    if (!row) return 0;
    if (row >> 28) return ~0u;
    u32 k = 0, slots = 0, order = 0, used = 0;
    for (u32 i = 0; row; ++i, row >>= 4) {
        u32 v = row & 15;
        if (!v) continue;
        if (v > 7 || (used & (1u << v))) return ~0u;
        u32 digit = v - 1;
        for (u32 bits = used & ((1u << v) - 1); bits; bits &= bits - 1)
            --digit;
        order = order * (7 - k) + digit;
        used |= 1u << v;
        slots += choose[i][++k];
    }
    return base[k] + slots * permutations[k] + order;
}

u32 va_unrank(u32 code) {
    if (!code) return 0;
    if (code >= 130922) return ~0u;
    u32 k = 7;
    while (code < base[k]) --k;
    code -= base[k];
    u32 slots = code / permutations[k], order = code % permutations[k];
    u32 mask = 0, left = k;
    for (int i = 6; i >= 0 && left; --i) {
        if (slots >= choose[i][left]) {
            mask |= 1u << i;
            slots -= choose[i][left--];
        }
    }
    unsigned char digits[7];
    for (u32 j = k; j; --j) {
        digits[j-1] = order % (8-j);
        order /= 8-j;
    }
    u32 row = 0, used = 0, j = 0;
    for (u32 i = 0; mask; ++i, mask >>= 1) {
        if (!(mask & 1)) continue;
        u32 skip = digits[j++];
        for (u32 v = 1; v <= 7; ++v) {
            if (used & (1u << v)) continue;
            if (!skip) {
                row |= v << (4*i);
                used |= 1u << v;
                break;
            }
            --skip;
        }
    }
    return row;
}
