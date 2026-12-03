# 门订 · 社区屋顶观景开放告示增量索引

枫园社区在 Cedar 与 Linden 各有一个观景入口。值班组曾按每次排版重刷整站索引，旧口径会在回退时复活，定时安排也会被误当作已发布。门订分别保留房门检查、纸面措辞、签版增量和最终公众入口答复。

```sh
python3 -m app seed
python3 -m app demo
python3 -m app call find-gate-notice --body '{"query":"skyline terrace"}'
docker compose up -d --build --wait
curl http://127.0.0.1:18701/health
```

Python 3.11.2 及标准库。网关、API、调度、快照存储、审计五服务。用 `POST /session` 领取令牌，`GET /commands` 查看角色入口。

| 角色 | 口令 | 工作 |
|---|---|---|
| admin | admin-demo | 登物理入口与检查、审核措辞、定时发布、终止和恢复版次 |
| operator | operator-demo | 为某入口拟告示和增量、预览索引、置顶当前告示 |
| viewer | viewer-demo | 搜当前开放和关门通告，按到访时点读入口答复 |

1. 门务登 Cedar 北梯和 Linden 电梯入口，范围由已签检查时窗和人数控制。
2. 校对员复核准备出的 Cedar 状态告示。未核文稿不能进入目录。
3. 写入只涉及 Cedar 的增量。Cedar 新文入自己的倒排快照，Linden 继续读取原始版的词条。
4. 管理员签定时发布。访客即使查未来到达时间，也只依据已经实际生效的发布版。
5. Cedar 入口在装修退役后被终止。置顶和旧版都不能让它重新显示。
6. 签发一份恢复版恢复旧措辞。现行处于终止的系列继续屏蔽，Linden 的有效告示仍可查。

源码见 `domain/`，关系约束见 `domain/schema.sql` 和两个迁移。使用口径见 [门务公示版次](docs/exhibition-editions.md)。许可证见 [LICENSE](LICENSE)。
