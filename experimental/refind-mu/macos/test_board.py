# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import gzip
import struct
from tempfile import TemporaryDirectory
from unittest import TestCase

import candidate as c
import preflight as p


class CandidateGuards(TestCase):
    def parts(self, *, zipped=False, wrapped=False):
        head = bytearray(p.PAGE)
        head[:8]=b"ANDROID!"
        struct.pack_into("<IIII16xI",head,8,8192,5,0,1584,4)
        k=bytearray(8192)
        struct.pack_into("<IIQQQ",k,0,0x14000010,0x14000080,0,8192,8)
        k[56:60]=b"ARMd"
        k[64:192]=b"D"*128
        return bytes(head),bytes(k),b"init\0",b"",wrapped,zipped

    place={"original_limit":8192,"shim_offset":2<<20,"end":(2<<20)+4096}

    def test_combination_preserves_every_original_byte_except_two_header_fields(self):
        original=self.parts()
        b=c.assemble(original,b"ROUTER",b"SHIM",self.place)
        _,kernel,ram,suffix,_,_=c.source_kernel(b,None)
        self.assertEqual(p.word(kernel,0),0x14000000+(8192>>2))
        self.assertEqual(kernel[4:16],original[1][4:16])
        self.assertEqual(kernel[24:8192],original[1][24:])
        self.assertEqual(p.word(kernel,16,8),self.place["end"])
        self.assertEqual((kernel[8192:8198],kernel[2<<20:],ram,suffix),(b"ROUTER",b"SHIM",b"init\0",b""))

    def test_wrapped_gzip_and_trailing_live_dtb_bytes(self):
        head,k,ram,_,_,_=self.parts()
        dtb=b"\xd0\x0d\xfe\xed"+struct.pack(">I",40)+bytes(32)
        b=c.assemble((head,k,ram,dtb,True,True),b"route",b"shim",self.place)
        _,kernel,initrd,suffix,wrapped,zipped=c.source_kernel(b,None)
        self.assertTrue(wrapped and zipped)
        self.assertEqual(suffix,dtb)
        self.assertEqual(initrd,ram)
        self.assertEqual(kernel[-4:],b"shim")

    def test_overlap_and_overflow(self):
        for place in (dict(self.place,original_limit=4096),dict(self.place,shim_offset=8192),
                      dict(self.place,end=(2<<20)+2)):
            with self.assertRaisesRegex(ValueError,"non-overlapping"):
                c.assemble(self.parts(),b"ROUTER",b"SHIM",place)

    def test_wrong_avb_digest_or_rollback_fields(self):
        payload=b"candidate"
        meta=dict(original_size=len(payload),partition_size=p.LIMIT,algorithm=0,
                  props={"android-version":"test"},rollback_index=4,rollback_index_location=1,flags=0)
        hook={"parse_avb_footer":lambda _:meta}
        c.verified_candidate(payload,hook,payload,self.place,meta)
        with self.assertRaisesRegex(ValueError,"readback differs"):
            c.verified_candidate(b"not it",hook,payload,self.place,meta)
        with self.assertRaisesRegex(ValueError,"policy fields"):
            c.verified_candidate(payload,hook,payload,self.place,dict(meta,rollback_index=1))

    def test_active_boot_import_needs_an_unambiguous_full_partition(self):
        import json
        with TemporaryDirectory() as d:
            path=Path(d)/"gpt.json"
            uuid="36d0abe6-4e56-49a2-9ee3-1323113d882b"
            part=dict(name="boot_a",uuid=uuid,size=p.LIMIT//4096)
            def write(rows): path.write_text(json.dumps(dict(partitiontable=dict(sectorsize=4096,partitions=rows))))
            write([part])
            self.assertEqual(c.readback_id([path]),uuid)
            write([part,dict(part)])
            with self.assertRaisesRegex(ValueError,"exactly one"):
                c.readback_id([path])
            write([dict(part,size=1)])
            with self.assertRaisesRegex(ValueError,"capacity"):
                c.readback_id([path])
