"""Exercise the patched queue conversion and entity index on the build host."""
from pathlib import Path
import subprocess
import sys
import tempfile

tree = Path(sys.argv[1])
msm = tree / "drivers/gpu/drm/msm"
header = (msm / "msm_gpu.h").read_text()
queues = (msm / "msm_submitqueue.c").read_text()
sched = (tree / "include/drm/gpu_scheduler.h").read_text()


def snippet(text, start, end):
    begin = text.index(start)
    return text[begin:text.index(end, begin) + len(end)]


source = """
#include <assert.h>
#include <errno.h>
struct msm_gpu { unsigned nr_rings; };
static unsigned div_u64_rem(unsigned n, unsigned d, unsigned *r)
{
    *r = n % d;
    return n / d;
}
"""
source += snippet(sched, "enum drm_sched_priority {", "};") + "\n"
source += snippet(header, "#define NR_SCHED_PRIORITIES ", "\n")
source += snippet(header, "static inline int msm_gpu_convert_priority(", "\n}")
source += """
static unsigned index_for(unsigned ring_nr, enum drm_sched_priority sched_prio)
{
"""
source += snippet(queues[queues.index("get_sched_entity("):], "unsigned idx =", ";")
source += """
    return idx;
}
int main(void)
{
    const enum drm_sched_priority expected[] = {
        DRM_SCHED_PRIORITY_HIGH, DRM_SCHED_PRIORITY_NORMAL, DRM_SCHED_PRIORITY_LOW
    };
    for (unsigned count = 1; count <= 4; ++count) {
        struct msm_gpu gpu = {count};
        unsigned ring;
        enum drm_sched_priority priority;
        for (unsigned p = 0; p < count * 3; ++p) {
            assert(!msm_gpu_convert_priority(&gpu, p, &ring, &priority));
            assert(ring == p / 3 && priority == expected[p % 3]);
            assert(index_for(ring, priority) == p);
        }
        assert(msm_gpu_convert_priority(&gpu, count * 3, &ring, &priority) == -EINVAL);
    }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    binary = Path(tmp) / "priority"
    subprocess.run(["cc", "-Wall", "-Werror", "-x", "c", "-", "-o", binary],
                   input=source, text=True, check=True)
    subprocess.run([binary], check=True)
print("MSM submitqueue priorities and entity indices passed")
