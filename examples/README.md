# 常态与现场缺口

`creek.json` 和 `flatbank.json` 是完整站点表。对应 `*-fragments.json` 保留同一批读数的独立两站分片，可经 `ingest` 乱序提交、调换顺序、重新切分与重放，`assemble` 后与完整表证据一致；冲突重发会被拒绝，缺读数的绝对分钟保持空缺。`fit-flatbank.json` 选择对该平坦水位曲线的两个候选（时滞 1 和 3 残差相同）。`reserve-flatbank.json` 提交随后实际的新峰（第 10 分钟），配合 `policy` 取 `cover`（合并的连续拦蓄段）或 `conditional`（两套等待波头证据的条件时段）。`gapped.json` 展示因共同域要求而被排除的比较分钟。
