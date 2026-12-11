package com.ruoyi.web.controller.drilling.centers;

import java.net.URI;
import java.util.*;

/** Maps actual sender instances; never infers a transport from the scene order. */
final class SimulatorConnectorSettings {
  private SimulatorConnectorSettings() {}

  static Map<String,Object> fetch(java.net.http.HttpClient client,String address,String token) {
    URI uri = managementUri(address);
    if (token.contains("\r") || token.contains("\n")) throw new IllegalArgumentException("访问令牌格式无效");
    try {
      var request = java.net.http.HttpRequest.newBuilder(uri).timeout(java.time.Duration.ofSeconds(5)).GET();
      if (!token.isEmpty()) request.header("Authorization","Bearer " + token);
      var response = client.send(request.build(), java.net.http.HttpResponse.BodyHandlers.ofInputStream());
      try (var stream = response.body()) {
        if (response.statusCode() == 401 || response.statusCode() == 403)
          throw new IllegalArgumentException("模拟器管理服务访问令牌无效或未填写");
        if (response.statusCode() != 200) throw new IllegalArgumentException("模拟器管理服务未返回有效配置");
        byte[] raw = stream.readNBytes(1048577);
        if (raw.length > 1048576) throw new IllegalArgumentException("模拟器配置响应过大");
        var payload = com.alibaba.fastjson.JSON.parseObject(new String(raw,java.nio.charset.StandardCharsets.UTF_8));
        var rows = payload.getJSONArray("bits");
        if (rows == null) throw new IllegalArgumentException("模拟器配置缺少钻头列表");
        var mapped = new ArrayList<Map<String,Object>>();
        for (Object row : rows) {
          if (!(row instanceof Map<?,?> rawRow)) throw new IllegalArgumentException("模拟器钻头配置格式无效");
          var values = new LinkedHashMap<String,Object>();
          rawRow.forEach((key,value)->values.put(key.toString(),value));
          mapped.add(map(values));
        }
        return Map.of("code",200,"rows",mapped);
      }
    } catch (IllegalArgumentException e) { throw e; }
    catch (InterruptedException e) { Thread.currentThread().interrupt(); throw new IllegalArgumentException("读取模拟器配置已中断"); }
    catch (Exception e) { throw new IllegalArgumentException("无法读取模拟器配置，请检查管理服务地址、端口和服务状态"); }
  }

  static URI managementUri(String address) {
    URI uri;
    try { uri = URI.create(address); } catch (Exception e) { throw new IllegalArgumentException("模拟器管理地址无效"); }
    if (!"http".equals(uri.getScheme()) || !"127.0.0.1".equals(uri.getHost())
        || uri.getPort() < 1024 || uri.getPort() > 65535 || uri.getRawUserInfo() != null
        || uri.getRawQuery() != null || uri.getRawFragment() != null
        || !(uri.getPath().isEmpty() || "/".equals(uri.getPath())))
      throw new IllegalArgumentException("模拟器管理地址须为本机 http://127.0.0.1:端口");
    return uri.resolve("/api/bits");
  }

  static Map<String,Object> map(Map<String,Object> row) {
    String type = Objects.toString(row.get("transport"), "");
    if (!Set.of("WITS_TCP","SERIAL","WITSML_1_4_1","WITSML_2_0","SQLITE","SQL_SERVER","CSV","EXCEL").contains(type))
      throw new IllegalArgumentException("模拟器返回了不支持的接口类型");
    var config = new LinkedHashMap<String,Object>();
    config.put("northReference", row.getOrDefault("wire_north", "TRUE_NORTH"));
    for (var pair : Map.of("wire_format","wireFormat","length_unit","lengthUnit","angle_unit","angleUnit",
        "witsml_protocol","witsmlProtocol","well_uid","wellUid","wellbore_uid","wellboreUid",
        "trajectory_uid","trajectoryUid","object_uri","objectUri","sql_table","table").entrySet())
      if (row.get(pair.getKey()) != null) config.put(pair.getValue(), row.get(pair.getKey()));
    String endpoint = Objects.toString(row.get("endpoint"), "");
    String host = Objects.toString(row.get("bind_host"), "127.0.0.1");
    if ("0.0.0.0".equals(host)) host = "127.0.0.1";
    if (!"127.0.0.1".equals(host)) throw new IllegalArgumentException("当前仅支持读取本机模拟钻头配置");
    int port;
    try { port = Integer.parseInt(Objects.toString(row.get("send_port"))); }
    catch (Exception e) { throw new IllegalArgumentException("模拟器发送端口无效"); }
    if (port < 1024 || port > 65535) throw new IllegalArgumentException("模拟器发送端口无效");
    if (endpoint.isBlank()) {
      String address = host + ":" + port;
      if (type.equals("WITS_TCP")) endpoint = "tcp://" + address;
      else if (type.startsWith("WITSML")) {
        String protocol = Objects.toString(config.get("witsmlProtocol"), "XML_HTTP");
        endpoint = protocol.equals("ETP12") ? "ws://" + address + "/etp"
            : "http://" + address + (protocol.equals("SOAP") ? "/store" : "/trajectory.xml");
      }
    }
    String warning = "";
    if (Set.of("SQLITE","SQL_SERVER").contains(type)) {
      config.put("mdColumn","md");config.put("incColumn","inclination");config.put("aziColumn","azimuth");
      config.put("timestampColumn","timestamp");config.put("backfillOnReconnect",true);
    }
    if (type.equals("SQL_SERVER")) {
      endpoint = "";
      warning = "需另行配置与模拟器同库的完整ODBC连接字符串；管理服务令牌不能作为数据库凭据。";
    } else if (endpoint.isBlank()) warning = "请先在模拟器启动并暂停此钻头，再读取实际设备或文件地址。";
    if (Set.of("CSV","EXCEL").contains(type) && !endpoint.isBlank()) {
      try { endpoint = java.nio.file.Path.of(URI.create(endpoint)).getParent().toString(); }
      catch (Exception e) { throw new IllegalArgumentException("模拟器文件地址无效"); }
      config.put("fileSourceMode","DIRECTORY");
      config.put("filePattern", Objects.toString(row.get("bit_id")) + (type.equals("CSV") ? ".csv" : ".xlsx"));
    }
    var result = new LinkedHashMap<String,Object>();
    result.put("bitId", Objects.toString(row.get("bit_id"),""));
    result.put("name", Objects.toString(row.get("name"),""));
    result.put("sourceWell", Objects.toString(row.get("well"),""));
    result.put("type",type);result.put("endpoint",endpoint);result.put("config",config);
    result.put("warning",warning);result.put("ready",!endpoint.isBlank() || type.equals("SQL_SERVER"));
    return result;
  }
}
