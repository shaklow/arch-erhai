// SPDX-License-Identifier: GPL-2.0-only
// One byte per block, including ext4 metadata and uninitialized block groups.
#include <ext2fs/ext2fs.h>

int main(int argc, char **argv)
{
    ext2_filsys fs;
    if (argc != 2 || ext2fs_open(argv[1], EXT2_FLAG_64BITS, 0, 0, unix_io_manager, &fs))
        return 1;
    if (fs->blocksize != 4096 || fs->super->s_first_data_block != 0 ||
        ext2fs_has_feature_bigalloc(fs->super) || ext2fs_read_block_bitmap(fs))
        return 1;
    blk64_t n = ext2fs_blocks_count(fs->super);
    for (blk64_t i = 0; i < n; ++i)
        if (putchar(!!ext2fs_test_block_bitmap2(fs->block_map, i)) == EOF)
            return 1;
    return ext2fs_close(fs) || fflush(stdout);
}
