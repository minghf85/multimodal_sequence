# Multimodal Sequence

一个用于管理多模态序列内容的 Python 包，适合把数据集整理成大模型更容易识别的序列格式。

它的核心思路很直接：
- 用 `Text / Image / Video / Audio / PDF` 组织一条序列
- 自动保存到 SQLite
- 可导出 Markdown
- 可转成大模型可消费的内容结构
- 支持文本中的媒体引用还原与互转

## 适合什么场景

- 数据集清洗
- 图文/音视频混合样本管理
- 需要把序列内容喂给大模型
- 需要把内容导出成 Markdown 做人工检查

## 有什么特殊

- 默认会自动保存，创建序列后会生成数据库记录
- 对音视频 URL，支持在需要时下载到本地缓存
- 不可访问的媒体 URL 会降级成文本占位符
- 支持把 `<image:0>` 这类引用恢复回媒体对象
- 支持把媒体对象转成 `<type:index>` 的文本格式，便于模型识别

## 安装

```bash
pip install .
```

开发模式：

```bash
pip install -e .
```

## 快速开始

```python
from multimodal_sequence import MultimodalSequence, Text, Image

seq = MultimodalSequence(
    Text("第一段文本"),
    Image("https://raw.githubusercontent.com/minghf85/imgbed/main/images/content.png", alt_text="示例图片"),
    Text("最后一段文本"),
    name="demo",
    description="multimodal demo",
    auto_save=False,
)

seq.save()
print(seq.id)
print(seq.to_markdown())
```

## 本地媒体示例

仓库 `tests/` 目录下提供了三个可直接用于测试的本地文件：

- `tests/content.png`
- `tests/Aria.mp3`
- `tests/p3.webm`

它们也对应了下面这三个远程资源：

- `https://raw.githubusercontent.com/minghf85/imgbed/main/images/content.png`
- `https://raw.githubusercontent.com/minghf85/imgbed/main/images/Aria.mp3`
- `https://raw.githubusercontent.com/minghf85/imgbed/main/images/p3.webm`

## 常用操作

```python
seq.append("新增文本")
seq.append("https://raw.githubusercontent.com/minghf85/imgbed/main/images/content.png")
seq.insert(1, Text("插入文本"))
item = seq.pop()
seq.save()
seq.update_markdown()
```

## 转换能力

### 文本化

把媒体项变成文本引用：

```python
text_seq = seq.textualize()
print(text_seq.get_text_content())
```

### 多模态化

把文本中的引用恢复回媒体对象：

```python
mm_seq = text_seq.multimodalize()
```

### 面向大模型的内容

```python
content = seq.to_mllm_content()
```

返回值类似：

```python
[
  {"type": "text", "text": "第一段文本"},
  {"type": "text", "text": "<image:0>"},
  {"type": "image", "url": "https://..."}
]
```

## 持久化

- 默认数据库：`multimodal_sequence/multimodal_sequences.db`
- Markdown 输出目录：`multimodal_sequence/mds/`
- URL 媒体下载缓存：`temp/`

如果你不想自动写库：

```python
seq = MultimodalSequence(auto_save=False)
seq.save()
```

## API 速查

### `MultimodalSequence`

- `append(item)`
- `insert(index, item)`
- `remove(item)`
- `pop(index=-1)`
- `clear()`
- `save(...)`
- `delete()`
- `load(sequence_id)`
- `list_all(limit=100, offset=0)`
- `search(query, limit=50)`
- `load_dataset(dataset_name)`
- `textualize()`
- `multimodalize()`
- `to_dict()`
- `to_mllm_content()`
- `to_markdown()`

### 媒体类型

- `Text(content)`
- `Image(content, alt_text=None, metadata=None)`
- `Video(content, duration=None, metadata=None)`
- `Audio(content, duration=None, metadata=None)`
- `PDF(content, title=None, metadata=None)`

## 构建分发

```bash
python -m build
```

或者：

```bash
python setup.py sdist bdist_wheel
```

## 测试

```bash
python -m unittest discover -s tests -v
```

## 注意

- 这个包依赖 SQLite 和本地文件系统
- 网络资源不可访问时会自动降级成文本占位符
- 如果你希望完全离线使用，建议先把远程媒体下载到本地

