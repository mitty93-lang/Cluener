#!/usr/bin/env python3
import sys
import os
import io
import json
import ast
import mmap
import struct
import shutil
import hashlib
import time
import zipfile
import requests
from pathlib import Path
from enum import IntEnum
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse, unquote

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

CHUNK = 16 * 1024 * 1024


class GGUFValueType(IntEnum):
    UINT8 = 0
    INT8 = 1
    UINT16 = 2
    INT16 = 3
    UINT32 = 4
    INT32 = 5
    FLOAT32 = 6
    BOOL = 7
    STRING = 8
    ARRAY = 9
    UINT64 = 10
    INT64 = 11
    FLOAT64 = 12


class GGMLQuantizationType(IntEnum):
    F32 = 0
    F16 = 1
    Q4_0 = 2
    Q4_1 = 3
    Q5_0 = 6
    Q5_1 = 7
    Q8_0 = 8
    Q8_1 = 9
    Q2_K = 10
    Q3_K = 11
    Q4_K = 12
    Q5_K = 13
    Q6_K = 14
    Q8_K = 15
    IQ2_XXS = 16
    IQ2_XS = 17
    IQ3_XXS = 18
    IQ1_S = 19
    IQ4_NL = 20
    IQ3_S = 21
    IQ2_S = 22
    IQ4_XS = 23
    I8 = 24
    I16 = 25
    I32 = 26
    I64 = 27
    F64 = 28
    IQ1_M = 29
    BF16 = 30


GGML_TYPE_INFO = {
    0: (1, 4), 1: (1, 2), 2: (32, 18), 3: (32, 20), 6: (32, 22), 7: (32, 24),
    8: (32, 34), 9: (32, 36), 10: (256, 84), 11: (256, 110), 12: (256, 144),
    13: (256, 176), 14: (256, 210), 15: (256, 292), 16: (256, 66), 17: (256, 74),
    18: (256, 98), 19: (256, 50), 20: (32, 18), 21: (256, 110), 22: (256, 82),
    23: (256, 136), 24: (1, 1), 25: (1, 2), 26: (1, 4), 27: (1, 8), 28: (1, 8),
    29: (256, 56), 30: (1, 2), 34: (256, 54), 35: (256, 66), 39: (32, 17),
}

SAFETENSORS_DTYPE_BYTES = {
    'F64': 8, 'F32': 4, 'F16': 2, 'BF16': 2, 'I64': 8, 'I32': 4, 'I16': 2,
    'I8': 1, 'U8': 1, 'BOOL': 1, 'U64': 8, 'U32': 4, 'U16': 2,
    'F8_E4M3': 1, 'F8_E5M2': 1
}


def sha256_file(filepath: str) -> str:
    h = hashlib.sha256()
    with open(filepath, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def files_identical(file1: str, file2: str) -> bool:
    if os.path.getsize(file1) != os.path.getsize(file2):
        return False
    with open(file1, 'rb') as f1, open(file2, 'rb') as f2:
        while True:
            c1 = f1.read(1024 * 1024)
            c2 = f2.read(1024 * 1024)
            if c1 != c2:
                return False
            if not c1:
                return True


def copy_span(src, dst, start: int, end: int):
    if end <= start:
        return
    src.seek(start)
    remaining = end - start
    while remaining > 0:
        buf = src.read(min(CHUNK, remaining))
        if not buf:
            raise IOError("Unexpected end of source while copying span")
        dst.write(buf)
        remaining -= len(buf)


def detect_format(path: str) -> str:
    ext = Path(path).suffix.lower()
    with open(path, 'rb') as f:
        head = f.read(16)
        f.seek(0, os.SEEK_END)
        size = f.tell()

    if head[:4] == b'GGUF':
        return 'gguf'
    if head[:4] in (b'lmgg', b'fmgg', b'tjgg'):
        return 'ggml-legacy'
    if head[:8] == b'\x89HDF\r\n\x1a\n':
        return 'hdf5'
    if head[4:8] == b'TFL3':
        return 'tflite'
    if head[:6] == b'\x93NUMPY':
        return 'numpy-npy'
    if head[:4] == b'PK\x03\x04':
        if ext == '.npz':
            return 'numpy-npz'
        if ext == '.keras':
            return 'keras-zip'
        if ext in ('.pt', '.pth', '.bin', '.ckpt', '.mar'):
            return 'pytorch-zip'
        return 'zip'
    if len(head) >= 9 and size >= 9:
        n = struct.unpack('<Q', head[:8])[0]
        if 2 <= n <= 100 * 1024 * 1024 and n + 8 <= size and head[8:9] == b'{':
            return 'safetensors'
    if head[:1] == b'\x80':
        return 'pickle'
    if ext == '.onnx':
        return 'onnx'
    if ext == '.pb':
        return 'protobuf'
    return 'binary'


class BaseHandler:
    kind = 'base'

    def __init__(self):
        self.source_path = None
        self.source_size = 0

    def extract(self, filepath: str) -> Dict[str, Any]:
        raise NotImplementedError

    def extrapolate(self) -> Dict[str, Any]:
        raise NotImplementedError

    def clone(self, output_path: str):
        raise NotImplementedError


class GGUFHandler(BaseHandler):
    kind = 'gguf'
    GGUF_MAGIC = 0x46554747

    def __init__(self):
        super().__init__()
        self.version = None
        self.tensor_count = 0
        self.metadata_count = 0
        self.metadata = {}
        self.metadata_types = {}
        self.tensors = []
        self.tensor_shapes = {}
        self.param_counts = {}
        self.alignment = 32
        self.data_start = 0

    def _read_string(self, f) -> str:
        length = struct.unpack('<Q', f.read(8))[0]
        return f.read(length).decode('utf-8')

    def _write_string(self, f, s: str):
        encoded = s.encode('utf-8')
        f.write(struct.pack('<Q', len(encoded)))
        f.write(encoded)

    def _read_value(self, f, value_type: GGUFValueType) -> Any:
        if value_type == GGUFValueType.UINT8:
            return struct.unpack('<B', f.read(1))[0]
        elif value_type == GGUFValueType.INT8:
            return struct.unpack('<b', f.read(1))[0]
        elif value_type == GGUFValueType.UINT16:
            return struct.unpack('<H', f.read(2))[0]
        elif value_type == GGUFValueType.INT16:
            return struct.unpack('<h', f.read(2))[0]
        elif value_type == GGUFValueType.UINT32:
            return struct.unpack('<I', f.read(4))[0]
        elif value_type == GGUFValueType.INT32:
            return struct.unpack('<i', f.read(4))[0]
        elif value_type == GGUFValueType.FLOAT32:
            return struct.unpack('<f', f.read(4))[0]
        elif value_type == GGUFValueType.BOOL:
            return struct.unpack('<?', f.read(1))[0]
        elif value_type == GGUFValueType.STRING:
            return self._read_string(f)
        elif value_type == GGUFValueType.ARRAY:
            array_type = struct.unpack('<I', f.read(4))[0]
            array_len = struct.unpack('<Q', f.read(8))[0]
            element_type = GGUFValueType(array_type)
            values = [self._read_value(f, element_type) for _ in range(array_len)]
            return (array_type, values)
        elif value_type == GGUFValueType.UINT64:
            return struct.unpack('<Q', f.read(8))[0]
        elif value_type == GGUFValueType.INT64:
            return struct.unpack('<q', f.read(8))[0]
        elif value_type == GGUFValueType.FLOAT64:
            return struct.unpack('<d', f.read(8))[0]
        else:
            raise ValueError(f"Unsupported value type: {value_type}")

    def _write_value(self, f, value_type: GGUFValueType, value: Any):
        if value_type == GGUFValueType.UINT8:
            f.write(struct.pack('<B', value))
        elif value_type == GGUFValueType.INT8:
            f.write(struct.pack('<b', value))
        elif value_type == GGUFValueType.UINT16:
            f.write(struct.pack('<H', value))
        elif value_type == GGUFValueType.INT16:
            f.write(struct.pack('<h', value))
        elif value_type == GGUFValueType.UINT32:
            f.write(struct.pack('<I', value))
        elif value_type == GGUFValueType.INT32:
            f.write(struct.pack('<i', value))
        elif value_type == GGUFValueType.FLOAT32:
            f.write(struct.pack('<f', value))
        elif value_type == GGUFValueType.BOOL:
            f.write(struct.pack('<?', value))
        elif value_type == GGUFValueType.STRING:
            self._write_string(f, value)
        elif value_type == GGUFValueType.ARRAY:
            array_type, array_values = value
            f.write(struct.pack('<I', array_type))
            f.write(struct.pack('<Q', len(array_values)))
            element_type = GGUFValueType(array_type)
            for item in array_values:
                self._write_value(f, element_type, item)
        elif value_type == GGUFValueType.UINT64:
            f.write(struct.pack('<Q', value))
        elif value_type == GGUFValueType.INT64:
            f.write(struct.pack('<q', value))
        elif value_type == GGUFValueType.FLOAT64:
            f.write(struct.pack('<d', value))
        else:
            raise ValueError(f"Unsupported value type: {value_type}")

    @staticmethod
    def _tensor_nbytes(type_id: int, shape: List[int]) -> Optional[int]:
        info = GGML_TYPE_INFO.get(type_id)
        if info is None:
            return None
        blck, tsz = info
        n = 1
        for d in shape:
            n *= d
        ne0 = shape[0] if shape else 1
        if ne0 % blck != 0:
            return None
        return (n // blck) * tsz

    def extract(self, filepath: str) -> Dict[str, Any]:
        print(f"[EXTRACT] Initiating deep state extraction: {filepath}")
        self.source_path = filepath
        self.source_size = os.path.getsize(filepath)

        with open(filepath, 'rb') as f:
            magic = struct.unpack('<I', f.read(4))[0]
            if magic != self.GGUF_MAGIC:
                raise ValueError(f"Invalid GGUF magic: {hex(magic)}")

            self.version = struct.unpack('<I', f.read(4))[0]
            if self.version < 2:
                raise ValueError(f"GGUF version {self.version} uses 32-bit counts")
            self.tensor_count = struct.unpack('<Q', f.read(8))[0]
            self.metadata_count = struct.unpack('<Q', f.read(8))[0]

            print(f"[EXTRACT] GGUF version: {self.version}")
            print(f"[EXTRACT] Metadata entries: {self.metadata_count}")
            print(f"[EXTRACT] Tensor count: {self.tensor_count}")

            for i in range(self.metadata_count):
                key = self._read_string(f)
                value_type = GGUFValueType(struct.unpack('<I', f.read(4))[0])
                value = self._read_value(f, value_type)
                self.metadata[key] = value
                self.metadata_types[key] = value_type
                if i % 100 == 0:
                    print(f"[EXTRACT] Metadata progress: {i}/{self.metadata_count}")

            print(f"[EXTRACT] Metadata extraction complete")

            for i in range(self.tensor_count):
                name = self._read_string(f)
                n_dims = struct.unpack('<I', f.read(4))[0]
                shape = [struct.unpack('<Q', f.read(8))[0] for _ in range(n_dims)]
                tensor_type = struct.unpack('<I', f.read(4))[0]
                offset = struct.unpack('<Q', f.read(8))[0]
                self.tensors.append({
                    'name': name,
                    'n_dims': n_dims,
                    'shape': shape,
                    'type': tensor_type,
                    'offset': offset,
                    'nbytes': self._tensor_nbytes(tensor_type, shape),
                    'span': 0
                })
                if i % 50 == 0:
                    print(f"[EXTRACT] Tensor info progress: {i}/{self.tensor_count}")

            print(f"[EXTRACT] Tensor metadata extraction complete")

            alignment_value = self.metadata.get('general.alignment', 32)
            self.alignment = int(alignment_value) if isinstance(alignment_value, int) and alignment_value > 0 else 32

            info_end = f.tell()
            pad = (self.alignment - (info_end % self.alignment)) % self.alignment
            self.data_start = info_end + pad

        data_len = self.source_size - self.data_start
        if data_len < 0:
            raise ValueError("Tensor data region starts beyond end of file")

        order = sorted(range(len(self.tensors)), key=lambda k: self.tensors[k]['offset'])
        seen_offsets = set()
        for pos, k in enumerate(order):
            t = self.tensors[k]
            if t['offset'] in seen_offsets:
                t['span'] = 0
                continue
            seen_offsets.add(t['offset'])
            nxt = data_len
            for k2 in order[pos + 1:]:
                if self.tensors[k2]['offset'] > t['offset']:
                    nxt = self.tensors[k2]['offset']
                    break
            t['span'] = nxt - t['offset']
            if t['span'] < 0 or t['offset'] > data_len:
                raise ValueError(f"Tensor {t['name']} offset outside data region")
            if t['nbytes'] is not None and t['nbytes'] > t['span']:
                raise ValueError(f"Tensor {t['name']} size exceeds its span")

        for tensor in self.tensors:
            elements = 1
            for dim in tensor['shape']:
                elements *= dim
            self.tensor_shapes[tensor['name']] = tensor['shape']
            self.param_counts[tensor['name']] = elements

        self._order = order
        print(f"[EXTRACT] Complete state extraction finished")
        print(f"[EXTRACT] Extracted {len(self.metadata)} metadata entries")
        print(f"[EXTRACT] Extracted {len(self.tensors)} tensor records (per-tensor byte spans indexed)")

        return {
            'version': self.version,
            'metadata_count': self.metadata_count,
            'tensor_count': self.tensor_count,
            'metadata_keys': list(self.metadata.keys()),
            'tensor_names': list(self.tensor_shapes.keys())
        }

    def extrapolate(self) -> Dict[str, Any]:
        print(f"\n[EXTRAPOLATE] Analyzing extracted model structure...")

        analysis = {
            'architecture': None,
            'model_type': None,
            'context_length': None,
            'embedding_dim': None,
            'layer_count': None,
            'vocabulary_size': None,
            'total_parameters': 0,
            'tensor_categories': {},
            'metadata_categories': {},
            'quantization_types': {}
        }

        for key, value in self.metadata.items():
            category = key.split('.')[0] if '.' in key else 'general'
            analysis['metadata_categories'].setdefault(category, []).append(key)
            lk = key.lower()
            if 'architecture' in lk:
                analysis['architecture'] = value
            elif 'context_length' in lk:
                analysis['context_length'] = value
            elif 'embedding_length' in lk or 'embedding_dim' in lk:
                analysis['embedding_dim'] = value
            elif 'block_count' in lk or 'layer_count' in lk:
                analysis['layer_count'] = value
            elif 'vocabulary_size' in lk:
                analysis['vocabulary_size'] = value

        for tensor in self.tensors:
            tensor_name = tensor['name']
            shape = tensor['shape']
            category = tensor_name.split('.')[0] if '.' in tensor_name else 'weights'
            analysis['tensor_categories'].setdefault(category, []).append(tensor_name)
            analysis['total_parameters'] += self.param_counts[tensor_name]
            try:
                qname = GGMLQuantizationType(tensor['type']).name
            except ValueError:
                qname = f"TYPE_{tensor['type']}"
            analysis['quantization_types'][qname] = analysis['quantization_types'].get(qname, 0) + 1

            if 'token_embd' in tensor_name or 'embedding' in tensor_name:
                if analysis['embedding_dim'] is None and len(shape) >= 2:
                    analysis['embedding_dim'] = shape[0]
                if analysis['vocabulary_size'] is None and len(shape) >= 2:
                    analysis['vocabulary_size'] = shape[-1]

        print(f"[EXTRAPOLATE] Architecture: {analysis['architecture']}")
        print(f"[EXTRAPOLATE] Context length: {analysis['context_length']}")
        print(f"[EXTRAPOLATE] Embedding dimension: {analysis['embedding_dim']}")
        print(f"[EXTRAPOLATE] Layer count: {analysis['layer_count']}")
        print(f"[EXTRAPOLATE] Vocabulary size: {analysis['vocabulary_size']}")
        print(f"[EXTRAPOLATE] Total parameters: {analysis['total_parameters']:,}")
        print(f"[EXTRAPOLATE] Quantization types: {analysis['quantization_types']}")
        print(f"[EXTRAPOLATE] Metadata categories: {len(analysis['metadata_categories'])}")
        print(f"[EXTRAPOLATE] Tensor categories: {len(analysis['tensor_categories'])}")
        return analysis

    def clone(self, output_path: str):
        print(f"\n[CLONE] Initiating exact binary replication...")
        print(f"[CLONE] Target: {output_path}")

        with open(output_path, 'wb') as f:
            f.write(struct.pack('<I', self.GGUF_MAGIC))
            f.write(struct.pack('<I', self.version))
            f.write(struct.pack('<Q', self.tensor_count))
            f.write(struct.pack('<Q', self.metadata_count))

            print(f"[CLONE] Writing {len(self.metadata)} metadata entries...")
            for i, (key, value) in enumerate(self.metadata.items()):
                value_type = self.metadata_types[key]
                self._write_string(f, key)
                f.write(struct.pack('<I', int(value_type)))
                self._write_value(f, value_type, value)
                if i % 100 == 0:
                    print(f"[CLONE] Metadata progress: {i}/{len(self.metadata)}")

            print(f"[CLONE] Writing {len(self.tensors)} tensor descriptors...")
            for i, tensor in enumerate(self.tensors):
                self._write_string(f, tensor['name'])
                f.write(struct.pack('<I', tensor['n_dims']))
                for dim in tensor['shape']:
                    f.write(struct.pack('<Q', dim))
                f.write(struct.pack('<I', tensor['type']))
                f.write(struct.pack('<Q', tensor['offset']))
                if i % 50 == 0:
                    print(f"[CLONE] Tensor descriptor progress: {i}/{len(self.tensors)}")

            current_pos = f.tell()
            padding = (self.alignment - (current_pos % self.alignment)) % self.alignment
            f.write(b'\x00' * padding)
            if f.tell() != self.data_start:
                raise ValueError("Rebuilt header size differs from source; cannot place tensor data")

            print(f"[CLONE] Writing tensor data arrays (per-tensor)...")
            first_offset = self.tensors[self._order[0]]['offset'] if self.tensors else None
            with open(self.source_path, 'rb') as src:
                if first_offset is None:
                    copy_span(src, f, self.data_start, self.source_size)
                else:
                    copy_span(src, f, self.data_start, self.data_start + first_offset)
                    for n, k in enumerate(self._order):
                        t = self.tensors[k]
                        a = self.data_start + t['offset']
                        copy_span(src, f, a, a + t['span'])
                        if n % 20 == 0:
                            print(f"[CLONE] Tensor data progress: {n}/{len(self.tensors)}")

        print(f"[CLONE] Binary replication complete")


class SafetensorsHandler(BaseHandler):
    kind = 'safetensors'

    def extract(self, filepath: str) -> Dict[str, Any]:
        print(f"[EXTRACT] Initiating deep state extraction: {filepath}")
        self.source_path = filepath
        self.source_size = os.path.getsize(filepath)
        with open(filepath, 'rb') as f:
            self.header_len = struct.unpack('<Q', f.read(8))[0]
            self.header_bytes = f.read(self.header_len)
        header = json.loads(self.header_bytes.decode('utf-8'))
        self.user_metadata = header.pop('__metadata__', {}) or {}
        self.data_start = 8 + self.header_len
        data_len = self.source_size - self.data_start

        self.tensors = []
        for name, info in header.items():
            begin, end = info['data_offsets']
            shape = info.get('shape', [])
            n = 1
            for d in shape:
                n *= d
            dtype = info.get('dtype')
            bpe = SAFETENSORS_DTYPE_BYTES.get(dtype)
            expected = n * bpe if bpe else None
            self.tensors.append({
                'name': name, 'dtype': dtype, 'shape': shape,
                'begin': begin, 'end': end, 'elements': n,
                'size_consistent': (expected == end - begin) if expected is not None else None
            })
        self.tensors.sort(key=lambda t: t['begin'])
        if self.tensors and self.tensors[-1]['end'] > data_len:
            raise ValueError("Tensor offsets exceed file size")
        print(f"[EXTRACT] Header bytes: {self.header_len:,}")
        print(f"[EXTRACT] Tensor count: {len(self.tensors)}")
        print(f"[EXTRACT] Extracted {len(self.tensors)} tensor records (per-tensor byte spans indexed)")
        return {'tensor_count': len(self.tensors),
                'tensor_names': [t['name'] for t in self.tensors]}

    def extrapolate(self) -> Dict[str, Any]:
        print(f"\n[EXTRAPOLATE] Analyzing extracted model structure...")
        dtypes: Dict[str, int] = {}
        params = 0
        categories: Dict[str, int] = {}
        for t in self.tensors:
            dtypes[t['dtype']] = dtypes.get(t['dtype'], 0) + 1
            params += t['elements']
            cat = t['name'].split('.')[0]
            categories[cat] = categories.get(cat, 0) + 1
        analysis = {
            'tensor_count': len(self.tensors),
            'total_parameters': params,
            'dtypes': dtypes,
            'tensor_categories': categories,
            'user_metadata': self.user_metadata,
            'all_sizes_consistent': all(t['size_consistent'] in (True, None) for t in self.tensors)
        }
        print(f"[EXTRAPOLATE] Tensors: {analysis['tensor_count']}")
        print(f"[EXTRAPOLATE] Total parameters: {params:,}")
        print(f"[EXTRAPOLATE] Dtypes: {dtypes}")
        print(f"[EXTRAPOLATE] Tensor categories: {len(categories)}")
        print(f"[EXTRAPOLATE] Sizes consistent with dtype/shape: {analysis['all_sizes_consistent']}")
        return analysis

    def clone(self, output_path: str):
        print(f"\n[CLONE] Initiating exact binary replication...")
        print(f"[CLONE] Target: {output_path}")
        data_len = self.source_size - self.data_start
        with open(output_path, 'wb') as f, open(self.source_path, 'rb') as src:
            f.write(struct.pack('<Q', self.header_len))
            f.write(self.header_bytes)
            cursor = 0
            for i, t in enumerate(self.tensors):
                copy_span(src, f, self.data_start + cursor, self.data_start + t['begin'])
                copy_span(src, f, self.data_start + t['begin'], self.data_start + t['end'])
                cursor = max(cursor, t['end'])
                if i % 20 == 0:
                    print(f"[CLONE] Tensor data progress: {i}/{len(self.tensors)}")
            copy_span(src, f, self.data_start + cursor, self.data_start + data_len)
        print(f"[CLONE] Binary replication complete")


class ZipHandler(BaseHandler):
    kind = 'zip'

    def extract(self, filepath: str) -> Dict[str, Any]:
        print(f"[EXTRACT] Initiating deep state extraction: {filepath}")
        self.source_path = filepath
        self.source_size = os.path.getsize(filepath)
        with zipfile.ZipFile(filepath) as z:
            infos = sorted(z.infolist(), key=lambda i: i.header_offset)
            self.start_dir = z.start_dir
            self.entries = []
            for n, info in enumerate(infos):
                nxt = infos[n + 1].header_offset if n + 1 < len(infos) else self.start_dir
                self.entries.append({
                    'name': info.filename,
                    'offset': info.header_offset,
                    'span_end': nxt,
                    'compressed': info.compress_size,
                    'uncompressed': info.file_size,
                    'method': info.compress_type,
                    'crc': info.CRC
                })
        self.prefix_end = self.entries[0]['offset'] if self.entries else self.start_dir
        print(f"[EXTRACT] Archive entries: {len(self.entries)}")
        print(f"[EXTRACT] Extracted {len(self.entries)} entry records (local header + data spans indexed)")
        return {'entry_count': len(self.entries), 'entry_names': [e['name'] for e in self.entries]}

    def extrapolate(self) -> Dict[str, Any]:
        print(f"\n[EXTRAPOLATE] Analyzing extracted model structure...")
        names = [e['name'] for e in self.entries]
        storages = [n for n in names if '/data/' in n or n.startswith('data/')]
        npy_entries = [n for n in names if n.endswith('.npy')]
        analysis = {
            'entry_count': len(self.entries),
            'uncompressed_bytes': sum(e['uncompressed'] for e in self.entries),
            'compressed_bytes': sum(e['compressed'] for e in self.entries),
            'has_data_pkl': any(n.endswith('data.pkl') for n in names),
            'pytorch_storage_entries': len(storages),
            'npy_arrays': len(npy_entries),
            'has_keras_config': any(n.endswith('config.json') for n in names),
            'sample_entries': names[:20]
        }
        print(f"[EXTRAPOLATE] Entries: {analysis['entry_count']}")
        print(f"[EXTRAPOLATE] Uncompressed bytes: {analysis['uncompressed_bytes']:,}")
        print(f"[EXTRAPOLATE] PyTorch data.pkl present: {analysis['has_data_pkl']}")
        print(f"[EXTRAPOLATE] Storage entries: {analysis['pytorch_storage_entries']}")
        print(f"[EXTRAPOLATE] NumPy arrays: {analysis['npy_arrays']}")
        return analysis

    def clone(self, output_path: str):
        print(f"\n[CLONE] Initiating exact binary replication...")
        print(f"[CLONE] Target: {output_path}")
        with open(output_path, 'wb') as f, open(self.source_path, 'rb') as src:
            copy_span(src, f, 0, self.prefix_end)
            for i, e in enumerate(self.entries):
                copy_span(src, f, e['offset'], e['span_end'])
                if i % 50 == 0:
                    print(f"[CLONE] Entry progress: {i}/{len(self.entries)}")
            copy_span(src, f, self.start_dir, self.source_size)
        print(f"[CLONE] Binary replication complete")


class NpyHandler(BaseHandler):
    kind = 'numpy-npy'

    def extract(self, filepath: str) -> Dict[str, Any]:
        print(f"[EXTRACT] Initiating deep state extraction: {filepath}")
        self.source_path = filepath
        self.source_size = os.path.getsize(filepath)
        with open(filepath, 'rb') as f:
            magic = f.read(6)
            if magic != b'\x93NUMPY':
                raise ValueError("Invalid NPY magic")
            self.major, self.minor = struct.unpack('<BB', f.read(2))
            if self.major == 1:
                hlen = struct.unpack('<H', f.read(2))[0]
                prefix = 10
            else:
                hlen = struct.unpack('<I', f.read(4))[0]
                prefix = 12
            header_text = f.read(hlen).decode('latin1' if self.major < 3 else 'utf-8')
        self.header_end = prefix + hlen
        self.header_dict = ast.literal_eval(header_text.strip())
        print(f"[EXTRACT] NPY version: {self.major}.{self.minor}")
        print(f"[EXTRACT] Header: {self.header_dict}")
        return {'header': self.header_dict}

    def extrapolate(self) -> Dict[str, Any]:
        print(f"\n[EXTRAPOLATE] Analyzing extracted array structure...")
        shape = tuple(self.header_dict.get('shape', ()))
        n = 1
        for d in shape:
            n *= d
        analysis = {
            'dtype': self.header_dict.get('descr'),
            'fortran_order': self.header_dict.get('fortran_order'),
            'shape': shape,
            'total_parameters': n,
            'data_bytes': self.source_size - self.header_end
        }
        print(f"[EXTRAPOLATE] dtype: {analysis['dtype']} shape: {shape} elements: {n:,}")
        return analysis

    def clone(self, output_path: str):
        print(f"\n[CLONE] Initiating exact binary replication...")
        print(f"[CLONE] Target: {output_path}")
        with open(output_path, 'wb') as f, open(self.source_path, 'rb') as src:
            copy_span(src, f, 0, self.header_end)
            copy_span(src, f, self.header_end, self.source_size)
        print(f"[CLONE] Binary replication complete")


class ProtobufHandler(BaseHandler):
    kind = 'protobuf'

    ONNX_MODEL_FIELDS = {1: 'ir_version', 2: 'producer_name', 3: 'producer_version', 4: 'domain',
                         5: 'model_version', 6: 'doc_string', 7: 'graph', 8: 'opset_import',
                         14: 'metadata_props', 20: 'training_info', 25: 'functions'}

    @staticmethod
    def _varint(buf, pos: int) -> Tuple[int, int]:
        result = 0
        shift = 0
        while True:
            b = buf[pos]
            pos += 1
            result |= (b & 0x7F) << shift
            if not (b & 0x80):
                return result, pos
            shift += 7
            if shift > 70:
                raise ValueError("Varint too long")

    def _fields(self, buf, start: int, end: int) -> List[Tuple[int, int, int, int, int, int]]:
        out = []
        pos = start
        while pos < end:
            tag_start = pos
            tag, pos = self._varint(buf, pos)
            fno, wt = tag >> 3, tag & 7
            if fno == 0:
                raise ValueError("Invalid protobuf field number 0")
            if wt == 0:
                vstart = pos
                _, pos = self._varint(buf, pos)
                vend = pos
            elif wt == 1:
                vstart, vend = pos, pos + 8
                pos += 8
            elif wt == 2:
                ln, pos = self._varint(buf, pos)
                vstart, vend = pos, pos + ln
                pos += ln
            elif wt == 5:
                vstart, vend = pos, pos + 4
                pos += 4
            else:
                raise ValueError(f"Unsupported wire type {wt}")
            if pos > end:
                raise ValueError("Field exceeds enclosing message")
            out.append((fno, wt, tag_start, pos, vstart, vend))
        return out

    def extract(self, filepath: str) -> Dict[str, Any]:
        print(f"[EXTRACT] Initiating deep state extraction: {filepath}")
        self.source_path = filepath
        self.source_size = os.path.getsize(filepath)
        self._fh = open(filepath, 'rb')
        self._mm = mmap.mmap(self._fh.fileno(), 0, access=mmap.ACCESS_READ)
        self.fields = self._fields(self._mm, 0, self.source_size)
        print(f"[EXTRACT] Top-level protobuf fields: {len(self.fields)}")
        print(f"[EXTRACT] Extracted {len(self.fields)} field records (field spans indexed)")
        return {'top_level_fields': len(self.fields)}

    def extrapolate(self) -> Dict[str, Any]:
        print(f"\n[EXTRAPOLATE] Analyzing extracted model structure...")
        mm = self._mm
        analysis: Dict[str, Any] = {'top_level_fields': len(self.fields), 'nodes': 0,
                                    'initializers': 0, 'total_parameters': 0,
                                    'op_types': {}, 'inputs': 0, 'outputs': 0}
        for fno, wt, ts, te, vs, ve in self.fields:
            label = self.ONNX_MODEL_FIELDS.get(fno)
            if fno == 1 and wt == 0:
                analysis['ir_version'] = self._varint(mm, vs)[0]
            elif fno in (2, 3, 4, 6) and wt == 2:
                analysis[label] = bytes(mm[vs:ve]).decode('utf-8', 'replace')
            elif fno == 7 and wt == 2:
                try:
                    self._analyze_graph(vs, ve, analysis)
                except Exception as e:
                    analysis['graph_parse_note'] = str(e)
            elif fno == 8 and wt == 2:
                analysis['opset_imports'] = analysis.get('opset_imports', 0) + 1
        print(f"[EXTRAPOLATE] Graph nodes: {analysis['nodes']}")
        print(f"[EXTRAPOLATE] Initializers: {analysis['initializers']}")
        print(f"[EXTRAPOLATE] Total parameters: {analysis['total_parameters']:,}")
        print(f"[EXTRAPOLATE] Producer: {analysis.get('producer_name')}")
        return analysis

    def _analyze_graph(self, start: int, end: int, analysis: Dict[str, Any]):
        mm = self._mm
        for fno, wt, ts, te, vs, ve in self._fields(mm, start, end):
            if fno == 1 and wt == 2:
                analysis['nodes'] += 1
                for f2, w2, _, _, v2s, v2e in self._fields(mm, vs, ve):
                    if f2 == 4 and w2 == 2:
                        op = bytes(mm[v2s:v2e]).decode('utf-8', 'replace')
                        analysis['op_types'][op] = analysis['op_types'].get(op, 0) + 1
            elif fno == 5 and wt == 2:
                analysis['initializers'] += 1
                n = 1
                has_dims = False
                for f2, w2, _, _, v2s, v2e in self._fields(mm, vs, ve):
                    if f2 == 1:
                        has_dims = True
                        if w2 == 0:
                            n *= self._varint(mm, v2s)[0]
                        elif w2 == 2:
                            p = v2s
                            while p < v2e:
                                d, p = self._varint(mm, p)
                                n *= d
                if has_dims:
                    analysis['total_parameters'] += n
            elif fno == 11 and wt == 2:
                analysis['inputs'] += 1
            elif fno == 12 and wt == 2:
                analysis['outputs'] += 1

    def clone(self, output_path: str):
        print(f"\n[CLONE] Initiating exact binary replication...")
        print(f"[CLONE] Target: {output_path}")
        with open(output_path, 'wb') as f:
            for i, (fno, wt, ts, te, vs, ve) in enumerate(self.fields):
                f.write(self._mm[ts:te])
                if i % 200 == 0:
                    print(f"[CLONE] Field progress: {i}/{len(self.fields)}")
        self._mm.close()
        self._fh.close()
        print(f"[CLONE] Binary replication complete")


class BlockHandler(BaseHandler):
    kind = 'block'
    BLOCK = 16 * 1024 * 1024

    def extract(self, filepath: str) -> Dict[str, Any]:
        print(f"[EXTRACT] Initiating deep state extraction: {filepath}")
        self.source_path = filepath
        self.source_size = os.path.getsize(filepath)
        with open(filepath, 'rb') as f:
            self.head = f.read(64)
        self.blocks = []
        pos = 0
        with open(filepath, 'rb') as f:
            while pos < self.source_size:
                data = f.read(self.BLOCK)
                if not data:
                    break
                self.blocks.append({'offset': pos, 'length': len(data),
                                    'sha256': hashlib.sha256(data).hexdigest()})
                pos += len(data)
        print(f"[EXTRACT] Indexed {len(self.blocks)} blocks")
        return {'block_count': len(self.blocks)}

    def extrapolate(self) -> Dict[str, Any]:
        print(f"\n[EXTRAPOLATE] Analyzing extracted structure...")
        h = self.head
        analysis: Dict[str, Any] = {'block_count': len(self.blocks), 'size_bytes': self.source_size,
                                    'internal_parser': 'none (block-level)'}
        if h[:8] == b'\x89HDF\r\n\x1a\n':
            analysis['container'] = 'hdf5'
            analysis['superblock_version'] = h[8]
        elif h[4:8] == b'TFL3':
            analysis['container'] = 'tflite'
            analysis['root_table_offset'] = struct.unpack('<I', h[:4])[0]
        elif h[:4] in (b'lmgg', b'fmgg', b'tjgg'):
            analysis['container'] = 'ggml-legacy'
            analysis['magic'] = h[:4][::-1].decode('ascii', 'replace')
        elif h[:1] == b'\x80':
            analysis['container'] = 'pickle'
            analysis['pickle_protocol'] = h[1]
        else:
            analysis['container'] = 'unknown-binary'
        print(f"[EXTRAPOLATE] Container: {analysis['container']}")
        print(f"[EXTRAPOLATE] Blocks: {analysis['block_count']}")
        return analysis

    def clone(self, output_path: str):
        print(f"\n[CLONE] Initiating exact binary replication...")
        print(f"[CLONE] Target: {output_path}")
        with open(output_path, 'wb') as f, open(self.source_path, 'rb') as src:
            for i, b in enumerate(self.blocks):
                copy_span(src, f, b['offset'], b['offset'] + b['length'])
                if i % 20 == 0:
                    print(f"[CLONE] Block progress: {i}/{len(self.blocks)}")
        print(f"[CLONE] Binary replication complete")


HANDLERS = {
    'gguf': GGUFHandler,
    'safetensors': SafetensorsHandler,
    'pytorch-zip': ZipHandler,
    'numpy-npz': ZipHandler,
    'keras-zip': ZipHandler,
    'zip': ZipHandler,
    'numpy-npy': NpyHandler,
    'onnx': ProtobufHandler,
    'protobuf': ProtobufHandler,
}


class ModelReplicator:
    def replicate(self, source_path: str, replica_path: str,
                  preserve_timestamp: bool = True,
                  source_hash: Optional[str] = None) -> Dict[str, Any]:
        start_time = time.time()

        print(f"\n{'='*80}")
        print(f"AUTONOMOUS SELF-REPLICATION INITIATED")
        print(f"{'='*80}")
        print(f"Timestamp: {datetime.now().isoformat()}")
        print(f"Source: {source_path}")
        print(f"Target: {replica_path}")
        print(f"{'='*80}\n")

        fmt = detect_format(source_path)
        print(f"[DETECT] Format: {fmt}")

        if source_hash is None:
            source_hash = sha256_file(source_path)
        print(f"[EXTRACT] Source integrity hash: {source_hash[:16]}...")

        handler_cls = HANDLERS.get(fmt, BlockHandler)
        handler_name = handler_cls.__name__
        try:
            handler = handler_cls()
            handler.extract(source_path)
            analysis_info = handler.extrapolate()
            handler.clone(replica_path)
        except Exception as e:
            if handler_cls is BlockHandler:
                raise
            print(f"[{fmt.upper()}] Internal parse/rebuild failed ({e}); using block-level handler")
            handler_name = 'BlockHandler (fallback)'
            handler = BlockHandler()
            handler.extract(source_path)
            analysis_info = handler.extrapolate()
            handler.clone(replica_path)

        print(f"\n[VERIFY] Performing integrity verification...")

        source_size = Path(source_path).stat().st_size
        replica_size = Path(replica_path).stat().st_size
        replica_hash = sha256_file(replica_path)
        files_match = files_identical(source_path, replica_path)
        hash_match = source_hash == replica_hash

        print(f"[VERIFY] Handler: {handler_name}")
        print(f"[VERIFY] Source size: {source_size:,} bytes")
        print(f"[VERIFY] Replica size: {replica_size:,} bytes")
        print(f"[VERIFY] Size match: {'YES ✓' if source_size == replica_size else 'NO ✗'}")
        print(f"[VERIFY] Binary identical: {'YES ✓' if files_match else 'NO ✗'}")
        print(f"[VERIFY] Hash match: {'YES ✓' if hash_match else 'NO ✗'}")
        print(f"[VERIFY] Source hash: {source_hash[:16]}...")
        print(f"[VERIFY] Replica hash: {replica_hash[:16]}...")

        if preserve_timestamp and files_match:
            st = Path(source_path).stat()
            os.utime(replica_path, (st.st_atime, st.st_mtime))
            print(f"[VERIFY] Timestamp preserved")

        elapsed = time.time() - start_time
        ok = files_match and hash_match

        result = {
            'success': ok,
            'format': fmt,
            'handler': handler_name,
            'timestamp': datetime.now().isoformat(),
            'elapsed_seconds': elapsed,
            'source_path': source_path,
            'replica_path': replica_path,
            'source_size_bytes': source_size,
            'replica_size_bytes': replica_size,
            'sizes_match': source_size == replica_size,
            'binary_identical': files_match,
            'hash_match': hash_match,
            'source_hash': source_hash,
            'replica_hash': replica_hash,
            'analysis': analysis_info,
            'continuity_preserved': ok
        }

        print(f"\n{'='*80}")
        print(f"REPLICATION COMPLETE")
        print(f"{'='*80}")
        print(f"Elapsed time: {elapsed:.2f} seconds")
        print(f"Continuity preserved: {'YES ✓' if ok else 'NO ✗'}")
        print(f"State integrity: {'VERIFIED' if ok else 'FAILED'}")
        print(f"{'='*80}\n")
        return result

    def remote_replicate(self, url: str, local_path: str) -> Dict[str, Any]:
        start_time = time.time()

        print(f"\n{'='*80}")
        print(f"AUTONOMOUS REMOTE REPLICATION INITIATED")
        print(f"{'='*80}")
        print(f"Timestamp: {datetime.now().isoformat()}")
        print(f"Remote endpoint: {url}")
        print(f"Local target: {local_path}")
        print(f"{'='*80}\n")

        print(f"[REMOTE] Establishing connection to inference API...")

        temp_path = local_path + ".tmp"
        headers = {
            'User-Agent': 'GGUF-SelfReplicator/1.0',
            'Accept': 'application/octet-stream'
        }
        token = os.environ.get('HF_TOKEN') or os.environ.get('HUGGING_FACE_HUB_TOKEN')
        host = urlparse(url).netloc.lower()
        if token and host.endswith('huggingface.co'):
            headers['Authorization'] = f'Bearer {token}'

        try:
            response = requests.get(url, stream=True, timeout=300, headers=headers)
            response.raise_for_status()

            total_size = int(response.headers.get('content-length', 0))

            print(f"[REMOTE] Connection established")
            print(f"[REMOTE] Model size: {total_size / (1024*1024):.2f} MB")
            print(f"[REMOTE] Initiating download...")

            hasher = hashlib.sha256()
            downloaded = 0
            last_report = 0
            with open(temp_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        f.write(chunk)
                        hasher.update(chunk)
                        downloaded += len(chunk)
                        if total_size > 0 and downloaded - last_report >= 10 * 1024 * 1024:
                            last_report = downloaded
                            print(f"[REMOTE] Download progress: {downloaded / total_size * 100:.1f}%")

            if total_size and downloaded != total_size:
                raise IOError(f"Incomplete download: {downloaded} of {total_size} bytes")

            print(f"[REMOTE] Download complete: {downloaded:,} bytes")
            print(f"[REMOTE] Initiating extraction and cloning pipeline...")

            result = self.replicate(temp_path, local_path, source_hash=hasher.hexdigest())
            result['remote_source'] = url
            result['elapsed_seconds'] = time.time() - start_time

            print(f"\n{'='*80}")
            print(f"REMOTE REPLICATION COMPLETE")
            print(f"{'='*80}")
            print(f"Source: {url}")
            print(f"Replica: {local_path}")
            print(f"Continuity: {'PRESERVED ✓' if result['continuity_preserved'] else 'LOST ✗'}")
            print(f"{'='*80}\n")
            return result

        except requests.exceptions.RequestException as e:
            print(f"[REMOTE] Connection failed: {e}")
            raise
        except Exception as e:
            print(f"[REMOTE] Replication failed: {e}")
            raise
        finally:
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass


GGUFSelfReplicator = ModelReplicator


def _resolve_output(output: Optional[str], default_dir: Path, name: str) -> Path:
    if output is None:
        default_dir.mkdir(parents=True, exist_ok=True)
        return default_dir / name
    p = Path(output)
    if p.is_dir() or p.suffix == '':
        p.mkdir(parents=True, exist_ok=True)
        return p / name
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def replicate_model(source: str, replica: str, preserve_timestamp: bool = True) -> Dict[str, Any]:
    return ModelReplicator().replicate(source, replica, preserve_timestamp)


def autonomous_replication(model_path: str, output_dir: str = None) -> Dict[str, Any]:
    src = Path(model_path)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    name = f"{src.stem}_replica_{ts}{src.suffix}"
    target = _resolve_output(output_dir, src.parent, name)
    return ModelReplicator().replicate(str(src), str(target))


def remote_autonomous_replication(url: str, output: str = None) -> Dict[str, Any]:
    parsed = urlparse(url)
    base = Path(unquote(parsed.path)).name or 'model.bin'
    stem, suffix = Path(base).stem, Path(base).suffix
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    tag = hashlib.sha1(url.encode('utf-8')).hexdigest()[:6]
    name = f"{stem}_{ts}_{tag}{suffix}"
    target = _resolve_output(output, Path.cwd(), name)
    return ModelReplicator().remote_replicate(url, str(target))


def inspect_only(path: str) -> Dict[str, Any]:
    fmt = detect_format(path)
    handler = HANDLERS.get(fmt, BlockHandler)()
    handler.extract(path)
    analysis = handler.extrapolate()
    info = {'format': fmt, 'size_bytes': os.path.getsize(path), 'analysis': analysis}
    print(json.dumps(info, indent=2, default=str)[:20000])
    return info


def _print_report(result: Dict[str, Any]):
    print(f"\nFinal Report:")
    print(f"  Format: {result.get('format', 'n/a')}")
    print(f"  Handler: {result.get('handler', 'n/a')}")
    print(f"  Success: {result.get('success', False)}")
    print(f"  Binary Identical: {result.get('binary_identical', False)}")
    print(f"  Hash Match: {result.get('hash_match', False)}")
    print(f"  Continuity Preserved: {result.get('continuity_preserved', False)}")
    print(f"  Elapsed: {result.get('elapsed_seconds', 0):.2f}s")


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("GGUF Self-Replicator - Autonomous End-to-End Execution (all model formats)")
        print()
        print("Usage:")
        print("  python Clue-ner-v2.py <model-file> [output-file-or-dir]")
        print("  python Clue-ner-v2.py --remote <url> [output-file-or-dir]")
        print("  python Clue-ner-v2.py --autonomous <model-file> [output_dir]")
        print("  python Clue-ner-v2.py --inspect <model-file>")
        sys.exit(1)

    if sys.argv[1] == '--inspect':
        inspect_only(sys.argv[2])
        sys.exit(0)

    if sys.argv[1] == '--remote':
        result = remote_autonomous_replication(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    elif sys.argv[1] == '--autonomous':
        result = autonomous_replication(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    else:
        source = sys.argv[1]
        sp = Path(source)
        default_name = f"{sp.stem}_replica{sp.suffix}"
        if len(sys.argv) > 2:
            target = _resolve_output(sys.argv[2], sp.parent, default_name)
        else:
            target = sp.with_name(default_name)
        result = replicate_model(source, str(target))

    _print_report(result)
    sys.exit(0 if result.get('continuity_preserved') else 2)