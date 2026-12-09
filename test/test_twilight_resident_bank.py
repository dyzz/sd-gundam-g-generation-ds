"""Loader-window and script-pointer regressions for the local resident bank."""
import importlib.util
import io
import json
import struct
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from utils import text_codec

REPO = Path(__file__).resolve().parents[1]
# autoload list = source block 0x1B6860 + ITCM 0x520 + DTCM 0x20 + atlas 0x25F80 + pool A 0x48
LIST = 0x1B6860 + 0x520 + 0x20 + 0x25F80 + 0x48

def load_gate():
    spec = importlib.util.spec_from_file_location('twilight_gate', REPO/'test/run_static.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

class TwilightResidentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gate = load_gate()
        a = bytearray(0x1FD000)
        start = LIST
        struct.pack_into('<II', a, 0xB0C, 0x02000000+start, 0x02000000+start+48)
        for i,e in enumerate([(0x1FF8000,0x520,0),(0x27C0000,0x20,0),
                              (0x23027A0,0x25F80,0),(0x2328720,0x48,0)]):
            struct.pack_into('<III',a,start+i*12,*e)
        for p,v in [(0x1315C,0x23027A0),(0xA48F8,0x2348A00),(0xA496C,0x23C0000)]:
            struct.pack_into('<I',a,p,v)
        pool=json.loads((REPO/'data/zh/placements/briefing_blobs.json').read_text())
        docs=[pool]+[json.loads((REPO/'data'/r).read_text()) for r in pool['fragments']]
        for doc in docs:
            for row in doc['entries']:
                if 'payload_hex' not in row: continue  # save-list title (renderB, atlas_tail_labels)
                p=0x121000+int(row['offset'],16);raw=bytes.fromhex(row['payload_hex'])
                a[p:p+len(raw)]=raw
        cls.good=bytes(a)

    def accepts(self,a):
        rep=self.gate.Report()
        with redirect_stdout(io.StringIO()):self.gate.gate_autoload_bank_loader_safety(rep,{'a9':a})
        return rep.ok

    def test_local_layout_and_payload_accepted(self):
        self.assertTrue(self.accepts(self.good))

    def test_legacy_high_ram_autoload_rejected(self):
        a=bytearray(self.good);start=LIST
        struct.pack_into('<I',a,0xB10,0x02000000+start+60)
        struct.pack_into('<III',a,start+48,0x23E7000,0xA3D8,0)
        self.assertFalse(self.accepts(a))

    def test_reusing_loader_window_rejected(self):
        a=bytearray(self.good);struct.pack_into('<I',a,LIST+36,0x23EC000)
        self.assertFalse(self.accepts(a))

    def test_resident_corruption_and_live_font_donor_rejected(self):
        for off,value in [(0x121001,0),(0x1315C,0x0211A2A0)]:
            a=bytearray(self.good)
            if off==0x1315C:struct.pack_into('<I',a,off,value)
            else:a[off]=value
            self.assertFalse(self.accepts(a))

    def test_operand_mask_keeps_real_glyph_and_invalid_address(self):
        # E7 5B resembles the managed glyph 弑, but here belongs to an address.
        ref=struct.pack('<I',0x02125BE7)
        glyph=bytes.fromhex('e75b')
        invalid=struct.pack('<I',0x023E7001)
        raw=b'\x15'+ref+glyph+invalid+b'\0\0'
        masked=text_codec.mask_inline_bank_pointers(raw,[(0x02121000,0x0212B3D8)])
        self.assertEqual(masked,b'\x15'+b'\1'*4+glyph+invalid+b'\0\0')

if __name__=='__main__':unittest.main()
