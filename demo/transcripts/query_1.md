# Query 1

**Query:** What is the memory bandwidth of the Jetson Orin Nano 8GB?
**Model:** openai/gpt-oss-120b

## Tool calls
- `lookup_spec` {"product_id": "nvidia-jetson-orin-nano-8gb", "field": "memory_bw_gbps"} -> {"answer": 68, "unit": "GB/s", "product": "Jetson Orin Nano 8GB", "field": "memory_bw_gbps", "datasheet": "NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf", "page": 1, "super_mode_memory_bw_gbps": 102, "super_mode_unit": "GB/s", "super_mode_page": 1}

## Answer

**Jetson Orin Nano 8 GB – Memory Bandwidth**

| Mode | Memory bandwidth |
|------|-------------------|
| Standard | **68 GB/s** (NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf, p. 1) |
| Super (Super mode) | **102 GB/s** (NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf, p. 1) |

These values are taken directly from the product’s datasheet.
