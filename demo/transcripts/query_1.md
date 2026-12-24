# Query 1

**Query:** What is the memory bandwidth of the Jetson Orin Nano 8GB?
**Model:** openai/gpt-oss-120b

## Tool calls
- `lookup_spec` {"product_id": "nvidia-jetson-orin-nano-8gb", "field": "memory_bw_gbps"} -> {"answer": 68, "unit": "GB/s", "product": "Jetson Orin Nano 8GB", "field": "memory_bw_gbps", "datasheet": "NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf", "page": 1}
- `lookup_spec` {"product_id": "nvidia-jetson-orin-nano-8gb", "field": "memory_bw_super_gbps"} -> {"answer": 102, "unit": "GB/s", "product": "Jetson Orin Nano 8GB", "field": "memory_bw_super_gbps", "datasheet": "NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf", "page": 1}

## Answer

The Jetson Orin Nano 8 GB provides:

| Bandwidth type | Value |
|----------------|-------|
| Standard memory bandwidth (`memory_bw_gbps`) | **68 GB/s** (NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf, p. 1) |
| Super‑resolution memory bandwidth (`memory_bw_super_gbps`) | **102 GB/s** (NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf, p. 1) |

So the module’s regular memory bandwidth is 68 GB/s, and its super‑resolution bandwidth is 102 GB/s.
