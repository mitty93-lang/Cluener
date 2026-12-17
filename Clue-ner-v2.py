#!/usr/bin/env python3
import struct
import sys
import os
import json
import requests
import numpy as np
import shutil
from pathlib import Path
from enum import IntEnum
from typing import Any, Dict, List, Tuple, Optional
import io
import hashlib
import time
from datetime import datetime

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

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

class GGUFSelfReplicator:
    GGUF_MAGIC = 0x46554747
    GGUF_VERSION = 3

    def __init__(self):
        self.version = None
        self.tensor_count = 0
        self.metadata_count = 0
        self.metadata = {}
        self.metadata_types = {}
        self.tensors = []
        self.tensor_shapes = {}
        self.param_counts = {}
        self.alignment = 32
        self.source_hash = None
        self.source_path = None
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

    def _compute_file_hash(self, filepath: str) -> str:
        sha256 = hashlib.sha256()
        with open(filepath, 'rb') as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b''):
                sha256.update(chunk)
        return sha256.hexdigest()

    def extract(self, filepath: str) -> Dict[str, Any]:
        print(f"[EXTRACT] Initiating deep state extraction: {filepath}")

        self.source_path = filepath
        self.source_hash = self._compute_file_hash(filepath)
        print(f"[EXTRACT] Source integrity hash: {self.source_hash[:16]}...")

        with open(filepath, 'rb') as f:
            magic = struct.unpack('<I', f.read(4))[0]
            if magic != self.GGUF_MAGIC:
                raise ValueError(f"Invalid GGUF magic: {hex(magic)}")

            self.version = struct.unpack('<I', f.read(4))[0]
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
                    'offset': offset
                })

                if i % 50 == 0:
                    print(f"[EXTRACT] Tensor info progress: {i}/{self.tensor_count}")

            print(f"[EXTRACT] Tensor metadata extraction complete")

            alignment_value = self.metadata.get('general.alignment', 32)
            self.alignment = int(alignment_value) if isinstance(alignment_value, int) and alignment_value > 0 else 32

            info_end = f.tell()
            alignment_padding = (self.alignment - (info_end % self.alignment)) % self.alignment
            self.data_start = info_end + alignment_padding

            print(f"[EXTRACT] Indexing tensor data region (raw copy mode)...")

            for i, tensor in enumerate(self.tensors):
                elements = 1
                for dim in tensor['shape']:
                    elements *= dim
                self.tensor_shapes[tensor['name']] = tensor['shape']
                self.param_counts[tensor['name']] = elements

                if i % 20 == 0:
                    print(f"[EXTRACT] Tensor data progress: {i}/{self.tensor_count}")

        print(f"[EXTRACT] Complete state extraction finished")
        print(f"[EXTRACT] Extracted {len(self.metadata)} metadata entries")
        print(f"[EXTRACT] Indexed {len(self.tensor_shapes)} tensors")

        return {
            'version': self.version,
            'metadata_count': self.metadata_count,
            'tensor_count': self.tensor_count,
            'metadata_keys': list(self.metadata.keys()),
            'tensor_names': list(self.tensor_shapes.keys()),
            'source_hash': self.source_hash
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
            'metadata_categories': {}
        }

        for key, value in self.metadata.items():
            category = key.split('.')[0] if '.' in key else 'general'
            if category not in analysis['metadata_categories']:
                analysis['metadata_categories'][category] = []
            analysis['metadata_categories'][category].append(key)

            if 'architecture' in key.lower():
                analysis['architecture'] = value
            elif 'context_length' in key.lower():
                analysis['context_length'] = value
            elif 'embedding_length' in key.lower() or 'embedding_dim' in key.lower():
                analysis['embedding_dim'] = value
            elif 'block_count' in key.lower() or 'layer_count' in key.lower():
                analysis['layer_count'] = value
            elif 'vocabulary_size' in key.lower():
                analysis['vocabulary_size'] = value

        for tensor_name, shape in self.tensor_shapes.items():
            category = tensor_name.split('.')[0] if '.' in tensor_name else 'weights'
            if category not in analysis['tensor_categories']:
                analysis['tensor_categories'][category] = []
            analysis['tensor_categories'][category].append(tensor_name)

            analysis['total_parameters'] += self.param_counts[tensor_name]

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

            print(f"[CLONE] Streaming tensor data region...")
            with open(self.source_path, 'rb') as src:
                src.seek(self.data_start)
                shutil.copyfileobj(src, f, 16 * 1024 * 1024)

        print(f"[CLONE] Binary replication complete")

    def replicate(self, source_path: str, replica_path: str,
                  preserve_timestamp: bool = True) -> Dict[str, Any]:
        start_time = time.time()

        print(f"\n{'='*80}")
        print(f"AUTONOMOUS SELF-REPLICATION INITIATED")
        print(f"{'='*80}")
        print(f"Timestamp: {datetime.now().isoformat()}")
        print(f"Source: {source_path}")
        print(f"Target: {replica_path}")
        print(f"{'='*80}\n")

        extraction_info = self.extract(source_path)
        analysis_info = self.extrapolate()
        self.clone(replica_path)

        print(f"\n[VERIFY] Performing integrity verification...")

        source_size = Path(source_path).stat().st_size
        replica_size = Path(replica_path).stat().st_size
        replica_hash = self._compute_file_hash(replica_path)

        files_match = self._verify_files_identical(source_path, replica_path)
        hash_match = self.source_hash == replica_hash

        print(f"[VERIFY] Source size: {source_size:,} bytes")
        print(f"[VERIFY] Replica size: {replica_size:,} bytes")
        print(f"[VERIFY] Size match: {'YES ✓' if source_size == replica_size else 'NO ✗'}")
        print(f"[VERIFY] Binary identical: {'YES ✓' if files_match else 'NO ✗'}")
        print(f"[VERIFY] Hash match: {'YES ✓' if hash_match else 'NO ✗'}")
        print(f"[VERIFY] Source hash: {self.source_hash[:16]}...")
        print(f"[VERIFY] Replica hash: {replica_hash[:16]}...")

        if preserve_timestamp and files_match:
            source_stat = Path(source_path).stat()
            os.utime(replica_path, (source_stat.st_atime, source_stat.st_mtime))
            print(f"[VERIFY] Timestamp preserved")

        elapsed = time.time() - start_time

        result = {
            'success': True,
            'timestamp': datetime.now().isoformat(),
            'elapsed_seconds': elapsed,
            'source_path': source_path,
            'replica_path': replica_path,
            'source_size_bytes': source_size,
            'replica_size_bytes': replica_size,
            'sizes_match': source_size == replica_size,
            'binary_identical': files_match,
            'hash_match': hash_match,
            'source_hash': self.source_hash,
            'replica_hash': replica_hash,
            'version': self.version,
            'metadata_entries': self.metadata_count,
            'tensors_replicated': self.tensor_count,
            'tensor_data_extracted': len(self.tensor_shapes),
            'analysis': analysis_info,
            'continuity_preserved': files_match and hash_match
        }

        print(f"\n{'='*80}")
        print(f"REPLICATION COMPLETE")
        print(f"{'='*80}")
        print(f"Elapsed time: {elapsed:.2f} seconds")
        print(f"Continuity preserved: {'YES ✓' if result['continuity_preserved'] else 'NO ✗'}")
        print(f"State integrity: {'VERIFIED' if result['continuity_preserved'] else 'FAILED'}")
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

        try:
            response = requests.get(url, stream=True, timeout=300, headers={
                'User-Agent': 'GGUF-SelfReplicator/1.0',
                'Accept': 'application/octet-stream'
            })
            response.raise_for_status()

            total_size = int(response.headers.get('content-length', 0))

            print(f"[REMOTE] Connection established")
            print(f"[REMOTE] Model size: {total_size / (1024*1024):.2f} MB")
            print(f"[REMOTE] Initiating download...")

            downloaded = 0
            last_report = 0
            with open(temp_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total_size > 0 and downloaded - last_report >= 10 * 1024 * 1024:
                            last_report = downloaded
                            progress = (downloaded / total_size) * 100
                            print(f"[REMOTE] Download progress: {progress:.1f}%")

            print(f"[REMOTE] Download complete: {downloaded:,} bytes")
            print(f"[REMOTE] Initiating extraction and cloning pipeline...")

            replicator = GGUFSelfReplicator()
            result = replicator.replicate(temp_path, local_path)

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

    def _verify_files_identical(self, file1: str, file2: str) -> bool:
        chunk_size = 1024 * 1024

        with open(file1, 'rb') as f1, open(file2, 'rb') as f2:
            while True:
                chunk1 = f1.read(chunk_size)
                chunk2 = f2.read(chunk_size)

                if chunk1 != chunk2:
                    return False

                if not chunk1:
                    return True


def replicate_model(source_gguf: str, replica_gguf: str,
                    preserve_timestamp: bool = True) -> Dict[str, Any]:
    replicator = GGUFSelfReplicator()
    return replicator.replicate(source_gguf, replica_gguf, preserve_timestamp)


def autonomous_replication(model_gguf_path: str, output_dir: str = None) -> Dict[str, Any]:
    source_path = Path(model_gguf_path)

    if output_dir is None:
        output_dir = source_path.parent

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    replica_name = f"{source_path.stem}_replica_{timestamp}{source_path.suffix}"
    replica_path = Path(output_dir) / replica_name

    replicator = GGUFSelfReplicator()
    return replicator.replicate(str(source_path), str(replica_path))


def remote_autonomous_replication(url: str, output_dir: str = None) -> Dict[str, Any]:
    if output_dir is None:
        output_dir = Path.cwd()

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    replica_name = f"remote_model_{timestamp}.gguf"
    replica_path = Path(output_dir) / replica_name

    replicator = GGUFSelfReplicator()
    return replicator.remote_replicate(url, str(replica_path))


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("GGUF Self-Replicator - Autonomous End-to-End Execution")
        print()
        print("Usage:")
        print("  python gguf_clone.py <model.gguf> [output.gguf]")
        print("  python gguf_clone.py --remote <url> [output.gguf]")
        print("  python gguf_clone.py --autonomous <model.gguf> [output_dir]")
        sys.exit(1)

    if sys.argv[1] == '--remote':
        url = sys.argv[2]
        output = sys.argv[3] if len(sys.argv) > 3 else None
        result = remote_autonomous_replication(url, output)
    elif sys.argv[1] == '--autonomous':
        model_path = sys.argv[2]
        output_dir = sys.argv[3] if len(sys.argv) > 3 else None
        result = autonomous_replication(model_path, output_dir)
    else:
        source = sys.argv[1]
        output = sys.argv[2] if len(sys.argv) > 2 else source.replace('.gguf', '_replica.gguf')
        result = replicate_model(source, output)

    print(f"\nFinal Report:")
    print(f"  Success: {result.get('success', False)}")
    print(f"  Binary Identical: {result.get('binary_identical', False)}")
    print(f"  Hash Match: {result.get('hash_match', False)}")
    print(f"  Continuity Preserved: {result.get('continuity_preserved', False)}")
    print(f"  Elapsed: {result.get('elapsed_seconds', 0):.2f}s")