# 分钟表和班组交接接口

`load` 取完整的 `survey`、闭区间 `compare` 及 `upstream`、`downstream` 数组。站点内分钟是唯一绝对坐标，物理量以整数记录。`fit` 接受同一 `survey` 和正整数 `lags`。传 `run` 时，按该 ID 冻结结果。每个候选使用共同的上游分钟。误差是下游变化减上游变化，平方和用整数累积。`evidence` 可从 `run` 和 `lag` 取每对真实分钟和残差。

`reserve` 提供 `reservation`、`run`、`threshold`、`hold_minutes`、后续 `readings`。唯一可支持的时滞将达到门槛的分钟投到真实闸口延时窗口。时间段用左闭右开表示。`assign` 将一份预约交给具体 `gate` 和 `assignment`。`accept` 带 `assignment`、`operator`、`observed_minute` 和当时的 `digest`。`handover` 返回原签发指令和签收。
