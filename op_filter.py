import csv
import sys
import io

def process(key, value, args):
    # App 1 Stage 1: Filter
    # Args 格式: "pattern,column_index" (用于 App 1) 或 "pattern" (用于 App 2)
    
    pattern = args
    col_idx = None

    # 解析参数
    if ',' in args:
        parts = args.rsplit(',', 1)
        # 检查最后一部分是否为数字（列索引）
        if parts[1].strip().isdigit():
            pattern = parts[0]
            col_idx = int(parts[1])

    # 1. 过滤逻辑 (Case Sensitive)
    if pattern not in value:
        return []

    # 2. 提取 Key 逻辑
    extracted_key = key # 默认保留原 Key (文件名:行号)
    
    # 如果指定了列索引 (App 1)，则必须提取该列作为新 Key
    # 这样下游的 AggregateByKey 才能收到正确分组的数据
    if col_idx is not None:
        try:
            f = io.StringIO(value.strip())
            reader = csv.reader(f)
            row = next(reader)
            if col_idx < len(row):
                extracted_key = row[col_idx]
                # 处理空数据作为独立 Key (根据需求)
                if extracted_key == "":
                    extracted_key = "EMPTY_KEY" 
            else:
                extracted_key = "MISSING_COL"
        except:
            extracted_key = "PARSE_ERROR"
            
    # App 2 (无 col_idx) -> Key=None (不改变 Key 也没事，因为 Stage 2 是 Transform)
    # 但为了安全，App 2 也可以保留原 Key
    if col_idx is None:
        # 对于 App 2，Key 用于 Partition，保留原 Key (Source 生成的) 可以保证负载均衡
        pass

    return [(extracted_key, value)]