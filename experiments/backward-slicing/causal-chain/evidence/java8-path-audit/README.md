# 2026-11-30 · v3 扩样、Java 配对与路径诊断

## 已完成

- 按前作 OpenCode / DeepSeek-v4-pro / 300 秒的原版细粒度评分筛选 Java 17 例、Python 13 例。修复简报超预算回退、显式出口展示顺序、Python 动态入口与基础断言观察后，Java 注入从 5 增至 8，Python 从 2 增至 7。其余 15 例与冻结 Base 逐字节一致。7 个 Python 注入案例已完成双文件 TASK.md 包装预览，Python 生成次数为 0。[逐例门控记录](gate-30.csv)
- 8 个 Java 注入案例各生成 Base、Current 一次，共 16 个任务。两组使用相同脱敏工作区、OpenCode 1.19.6、DeepSeek-v4-pro、300 秒预算和冻结 Java 镜像。按原版 Spoon AST 提取及分层评分，原测试通过数均为 7/8。7 对有共同数值的 Stub Output F1 均值从 0.497 降到 0.424，5 对持平、2 对下降。每例平均 token 从 249,095 升至 319,799。Spring Boot Admin 的 Base 超时空交付，仍计入通过率与开销。每项配对均值的分母见 CSV。[冻结协议](protocol.json) · [逐臂成绩](java8-results.csv) · [分组均值](java8-means.csv)

## 隔离诊断

8 份参考测试均在冻结容器中回放通过。Current 生成的测试有 7/8 与参考产生相同的 CUT 行序列，例外是 Apollo。相同行序列只证明执行经过相同行，不保证依赖值、交互或最终断言正确。

| 案例 | 参考路径与候选、简报的关系 | 诊断 |
|---|---|---|
| Apollo JSON | 参考的非灰度缓存未命中路线在四条候选中已缺失；正文只展示灰度路线 | 输出断言允许两条路线，保留的 watchKeys 初始化提示缓存场景 |
| Spring Boot Admin | 候选均假定直接 health URL 非空；参考从 base URL 拼接 | Agent 仍走回参考路线。在参考测试中仅将 `"/admin/health"` 改为 `"admin/health"`，测试和 CUT 行序列均相同；改为 `"/admin/WRONG"` 则断言失败 |
| gRPC 5f9d000a | L124 的 TLS handler 路径在候选与正文中 | 两组都命中，输出构造写法不唯一 |
| Dubbo testInvokeWithDefault | 候选有 L141 正确出口，但 L79 守卫不符；正文仅保留 L148 | Current 实际命中 L141，仍因返回 dubbo 而非断言要求的 person 失败 |
| Dubbo testInvokeWithMethodArgumentSizeIsNot3 | 正确短路守卫在第 4 条候选；正文保留相同出口但守卫不同 | 可见的两元素数组足以区分，适合单独检验候选排序 |
| Zipkin 9674c46f | L98 正确抛出点在候选与正文中 | 两组均恢复消息中的 UUID 与版本；AST 输出分数仍受表达形式影响 |
| gRPC 9016cf55 | L199 的 TLS handler 路径在候选与正文中 | 两组同轨迹同分，增强组少用 47,338 token、3 轮交互 |
| Dubbo GenericImplFilterTest | 候选均指向 L119，参考从 L94 返回 | Current 仍命中参考路线并通过；少一条参考 Stub 与测试行为错误需分别评价 |

Apollo 新增 All Paths、Oracle Path 各一次诊断生成，复用上轮 Base、Current。四组原测试均通过。Stub Output F1 依次为 Base 0.909、Current 0.600、All Paths 0.727、Oracle 0.909。除 Current 外，三组均与参考 CUT 行序列一致。Oracle 只获知参考分支与源码坐标，未提供参考 Stub。Oracle 改善了 Current，但没有超过 Base；它同时补入了候选中缺失的路线，因此本例无法单独估计排序收益。各臂仅一次生成。[四组原始成绩](apollo-diagnostic.csv)

## 下次从哪里继续

优先把两个问题拆开验证。用 Dubbo 的两元素数组案例固定候选集合，只改变展示顺序，检查正确守卫是否影响生成。用 testInvokeWithDefault 固定正确出口，检查可见断言中的返回内容能否传递到 Stub。对 Spring Boot Admin 一类取值，同时记录 AST 忠实度与单变量回放的行为差异。这些是待验证假设，尚未实现新的场景识别或值约束模块。

参考测试、轨迹和 Oracle 只用于独立诊断。生成工作区继续只使用冻结脱敏输入；本目录是研究证据，不作生成输入。

后续已完成 [Dubbo 返回内容约束四组实验](../dubbo-behavior-constraints/README.md)，包含 12 个独立会话、行为回放、忠实度和开销。
