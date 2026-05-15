# 专利名称检索生成agent

一个本地单用户桌面 agent，用于根据客户技术领域检索发明专利候选，并按普通发明、优审发明、预审发明三种模式生成规范化专利名称和简介。

## 启动

```bat
launch.bat
```

或：

```bat
set PYTHONPATH=%CD%\src
py -3 -m patent_namer
```

## 默认约定

- 默认检索源：CPRS。
- 默认改写模型：DeepSeek OpenAI-compatible API。
- 预审查询：实时查询 JJSIP，并缓存到 `data/cache/preexam_cache.json`。
- 优审数据：项目优先读取 `data/priority/basis_rows.xlsx` 与 `data/priority/.basis_index.json`。
- 配置写入本机 `.env`，不提交密钥。

## 输出约束

普通发明不附分类号；优审发明、预审发明附分类号。简介必须按“针对...，提出...，解决...，产生...”形成闭环，每件专利单独成段。

## 测试

```bat
set PYTHONPATH=%CD%\src
py -3 -m unittest discover -s tests -v
```
