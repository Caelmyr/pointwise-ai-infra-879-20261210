# 漫滩闸站传播时滞的分片数值对齐与预警交接

## 本机运行

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m reachlag demo
PYTHONPATH=src python3 -m reachlag bench --size 120 --batch-size 13
PYTHONPATH=src python3 -m reachlag fuzz --repeat 20
```

## 现场操作

用 `PYTHONPATH=src python3 -m reachlag demo --state /tmp/warnings.json` 生成实际预约与签收。用 `handover --state /tmp/warnings.json --json '{"assignment":"morning"}'` 读回，或用 `print-shift --state /tmp/warnings.json --assignment morning --output /tmp/morning.csv` 导出值班表。所有子命令均通过同一模块启动。

两台采集器独立拆批时，对每个分片调用 `ingest`（载荷含 `survey`、`compare`、`station`、`fragment`、`readings`），可乱序、可重发；`intake-status` 查看两站到片情况，两站到齐后用 `assemble` 组装，再按 `fit`、`reserve`、`assign`、`accept` 交接。冲突重发会被拒绝，缺读数分钟不补零。

时滞并列时，`reserve` 用 `policy` 选择 `cover`（合并为连续已承诺拦蓄段）或 `conditional`（保持 `pending` 的候选时段）；后者须用 `confirm-reserve` 提供可核对的波头到达分钟，确认后才会签发绝对启闭分钟。`reserve-audit` 可随时核对真实承诺与等待条件。

`serve --state PATH` 提供 HTTP 入口。`GET /routes` 返回所有操作的 URL 及请求方法。

## 可选容器

`docker compose up --build` 启动本地 HTTP 工作台。端口为 18571，状态写入挂载的 `/state`。
