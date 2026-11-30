## Navigation hints
Static candidate paths. Each group belongs to the listed test observations.
src/main/java/com/ctrip/framework/apollo/configservice/controller/ConfigFileController.java
- Test 104,105 via test 80
  - 155 helper queryConfig
  - 174 call Strings.isNullOrEmpty(clientIp)
  - 174 guard false Strings.isNullOrEmpty(clientIp)
  - 170 bind namespace = namespaceUtil.filterNamespaceName(namespace)
  - 172 bind namespace = namespaceUtil.normalizeNamespace(appId, namespace)
  - 179 bind hasGrayReleaseRule = grayReleaseRulesHolder.hasGrayReleaseRule(appId, clientIp, namespace)
  - 185 guard true hasGrayReleaseRule
  - 187 helper loadConfig
  - 234 bind apolloConfig = configController.queryConfig(appId, clusterName, namespace, dataCenter, "-1", clientIp, clientLabel, null, request, response)
  - 237 call apolloConfig.getConfigurations()
  - 237 guard false (apolloConfig == null) || (apolloConfig.getConfigurations() == null)
  - 243 guard outputFormat = JSON
  - 250 call apolloConfig.getConfigurations()
  - 250 bind result = ConfigFileController.GSON.toJson(apolloConfig.getConfigurations())
  - 254 return result
  - 187 return loadConfig(outputFormat, appId, clusterName, namespace, dataCenter, clientIp, clientLabel, request, response)
  - 154 bind result = queryConfig(ConfigFileController.ConfigFileOutputFormat.JSON, appId, clusterName, namespace, dataCenter, clientIp, clientLabel, request, response)
  - 158 guard false result == null
  - 162 return new ResponseEntity<>(result, jsonResponseHeaders, HttpStatus.OK)