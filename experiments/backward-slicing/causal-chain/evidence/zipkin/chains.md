# zipkin2.storage.cassandra.SchemaTest#getKeyspaceMetadata_failsWhenOneVersionLessThan3_11_3@9674c46f

- `src/main/java/zipkin2/storage/cassandra/Schema.java`
- `src/test/java/zipkin2/storage/cassandra/SchemaTest.java`

## type · SchemaTest.java:41:27

`assertThrows(RuntimeException.class, () -> Schema.getKeyspaceMetadata(session, "zipkin2"))`

- 本次调用 · SchemaTest.java:41:70 · `Schema.getKeyspaceMetadata(session, "zipkin2")`

**P1**

- 抛出 · Schema.java:96:28 · `new RuntimeException("node had no version: " + entry.getValue())`
- 条件 · Schema.java:94:40 · `one iteration · metadata.getNodes().entrySet()`
- 取值 · Schema.java:93:56 · `metadata = session.getMetadata()`
- 条件 · Schema.java:96:11 · `true · version == null`
- 取值 · Schema.java:95:15 · `version = entry.getValue().getCassandraVersion()`

**P2**

- 抛出 · Schema.java:98:9 · `new RuntimeException(String.format("Node %s is running Cassandra %s, but minimum version is 3.11.3", entry.getKey(), entry.getValue().getCassandraVersion()))`
- 调用 · Schema.java:100:11 · `entry.getKey()`
- 条件 · Schema.java:94:40 · `one iteration · metadata.getNodes().entrySet()`
- 调用 · Schema.java:100:27 · `entry.getValue().getCassandraVersion()`
- 调用 · Schema.java:100:27 · `entry.getValue()`
- 条件 · Schema.java:97:11 · `true · Version.parse("3.11.3").compareTo(version) > 0`
- 条件 · Schema.java:96:11 · `false · version == null`
- 共用步骤 · Schema.java 93, 95
- Unknown · Schema.java:94:40 · loop limited to zero or one iteration · metadata.getNodes().entrySet()

## message · SchemaTest.java:42:5

`assertEquals("Node 22222222-2222-2222-2222-222222222222 is running Cassandra 3.11.2, but minimum version is 3.11.3", ex.getMessage())`

- 本次调用 · SchemaTest.java:41:70 · `Schema.getKeyspaceMetadata(session, "zipkin2")`
- 同一候选路径 P2
- Unknown · Schema.java:94:40 · loop limited to zero or one iteration · metadata.getNodes().entrySet()

