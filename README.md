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

`serve --state PATH` 提供 HTTP 入口。`GET /routes` 返回所有操作的 URL 及请求方法。

## 可选容器

`docker compose up --build` 启动本地 HTTP 工作台。端口为 18571，状态写入挂载的 `/state`。
