## Navigation hints
Static candidate paths. Each group belongs to the listed test observations.
src/main/java/zipkin2/storage/cassandra/Schema.java
- Test 41 via test 41
  - 93 bind metadata = session.getMetadata()
  - 94 call metadata.getNodes()
  - 94 call metadata.getNodes().entrySet()
  - 94 iteration entry in metadata.getNodes().entrySet()
  - 95 call entry.getValue()
  - 95 bind version = entry.getValue().getCassandraVersion()
  - 96 guard true version == null
  - 96 call entry.getValue()
  - 96 throw new RuntimeException("node had no version: " + entry.getValue())
- Test 41,42 via test 41
  - 93 bind metadata = session.getMetadata()
  - 94 call metadata.getNodes()
  - 94 call metadata.getNodes().entrySet()
  - 94 iteration entry in metadata.getNodes().entrySet()
  - 95 call entry.getValue()
  - 95 bind version = entry.getValue().getCassandraVersion()
  - 96 guard false version == null
  - 97 call Version.parse("3.11.3")
  - 97 call Version.parse("3.11.3").compareTo(version)
  - 97 guard true Version.parse("3.11.3").compareTo(version) > 0
  - 100 call entry.getKey()
  - 100 call entry.getValue()
  - 100 call entry.getValue().getCassandraVersion()
  - 98 call String.format("Node %s is running Cassandra %s, but minimum version is 3.11.3", entry.getKey(), entry.getValue().getCassandraVersion())
  - 98 throw new RuntimeException(String.format("Node %s is running Cassandra %s, but minimum version is 3.11.3", entry.getKey(), entry.getValue().getCassandraVersion()))