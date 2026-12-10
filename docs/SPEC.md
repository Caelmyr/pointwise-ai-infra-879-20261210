# 分钟表、分片采集和班组交接接口

## 完整表与分片

`load` 取完整的 `survey`、闭区间 `compare` 及 `upstream`、`downstream` 数组。站点内分钟是唯一绝对坐标，物理量以整数记录。

两台采集器独立拆批时用 `ingest` 逐片提交，载荷含 `survey`、`compare`、`station`（upstream/downstream）、`fragment` 和 `readings`。分片可以乱序到达，也可以重发：

- 同一 `fragment` 重发且读数完全一致时为幂等重放，不新增记录；
- 同一 `fragment` 改数、或不同分片对同一绝对分钟给出不同水位时返回冲突，冲突不会被合成成新水位；
- 没有读数的绝对分钟保持空缺，绝不补 0，拟合时按共同域规则排除；
- `compare` 在首次到达后固定，后续分片不得改写。

`intake-status` 按站点回报已到分片、读数条数和已覆盖分钟段；两站都到齐后用 `assemble` 生成与 `load` 完全一致的工作表，再走同一条拟合与交接链路。组装后到达的一致分片仍是重放，冲突分片被拒绝。

## 拟合与预约

`fit` 接受同一 `survey` 和正整数 `lags`。传 `run` 时，按该 ID 冻结结果。每个候选使用共同的上游分钟。误差是下游变化减上游变化，平方和用整数累积。`evidence` 可从 `run` 和 `lag` 取每对真实分钟和残差。`compare-runs` 比较两次拟合的共同分钟、误差差异与候选增删。

`reserve` 提供 `reservation`、`run`、`threshold`、`hold_minutes`、后续 `readings`，时间段用左闭右开表示。`policy` 决定唯一时滞不成立时如何处理：

- `unique`（默认）：只接受唯一获胜时滞，并列时拒绝，旧值守端只认这种已承诺的绝对启闭分钟；
- `cover`：把每个候选时滞的窗口合并成一段连续拦蓄（会占用合并后的全部分钟，例如两个各两分钟的候选合并为四分钟），立即成为已承诺指令；
- `conditional`：保留各候选的精确条件时段，预约保持 `pending`，不产生任何启闭指令，`assign` 会被拒绝。

`reserve-audit` 明确返回 `status`、`actuatable`、`committed_instructions` 和等待中的 `waiting_arrivals`；等待条件不会被当作已启闭指令。`confirm-reserve` 用可核对的波头到达分钟（`observed_arrival`）确认唯一匹配的候选：没有候选匹配或多个候选同时匹配都会被拒绝。确认后预约转为 `committed`，只兑现被选中那一套精确时段。`simulate` 在 `pending` 时同时给出每个候选各自占用的分钟数。

## 交接

`assign` 将一份已承诺预约交给具体 `gate` 和 `assignment`；`pending` 预约不可签发。`accept` 带 `assignment`、`operator`、`observed_minute` 和当时的 `digest`。`handover` 返回原签发指令、签收以及 `commitment`（预约状态、策略、时滞和真实承诺时段），让值守端区分已承诺指令与等待中的条件。
