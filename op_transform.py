import csv
import io
import sys

def process(key, value, args):
    # App 2 Stage 2: Transform
    # 目标: 输出每行的前3个字段，逗号分隔。
    # 策略: 返回 Key=None，让 task_manager 只输出 Value。

    try:
        # value 是 CSV 的一行字符串
        f = io.StringIO(value.strip())
        reader = csv.reader(f)
        row = next(reader)
        
        # 提取前3列，不足3列则取所有
        selected = row[:3]
        
        result_value = ",".join(selected)
        
        # 返回 None 作为 Key，配合 task_manager 的优化
        return [(None, result_value)]
        
    except Exception as e:
        # 解析错误（空行等），忽略
        return []