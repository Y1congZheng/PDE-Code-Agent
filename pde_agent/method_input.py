"""Preserve TeX math as text for the model; never compile or execute TeX."""
import re


def prepare_method(text,format_hint="auto"):
    if format_hint not in ("auto","plain","tex"):
        raise ValueError("说明格式请选择auto、plain或tex。")
    if not isinstance(text,str) or not text.strip():
        raise ValueError("方法说明不能为空。")
    detected=bool(re.search(r"\\[A-Za-z]+\b|\$[^$]+\$|\\[\[(]",text))
    kind="tex" if format_hint=="tex" or (format_hint=="auto" and detected) else "plain"
    external=re.findall(r"\\(?:input|include|includegraphics|bibliography)\s*\{([^}]+)\}",text) if kind=="tex" else []
    prefix=("以下是用户提供的TeX/LaTeX数学说明。按公式、下标和时间层理解，不要把反斜杠当作普通转义后删除。"
            "保留分式、梯度、拉普拉斯、参数与抽象算子的含义；宏定义如已提供可以参考。"
            "不执行TeX命令，不自动读取外部文件；如果依赖未附的宏、外部公式或未定义算子，必须明确询问，不能猜测。"
            "当前求解范围和独立方法规格仍然有效，识别符号不表示已经支持任意PDE。\n\n【原始TeX说明开始】\n")
    model_text=prefix+text+"\n【原始TeX说明结束】" if kind=="tex" else text
    return {"format":kind,"raw_text":text,"model_text":model_text,"external_references":external}
