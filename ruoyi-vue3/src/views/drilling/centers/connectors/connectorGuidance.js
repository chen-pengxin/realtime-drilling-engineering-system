export function connectorGuidance(type, protocol = 'XML_HTTP', fileSourceMode = 'DIRECTORY') {
  if (type === 'ACCESS_MDB') return {
    mode: fileSourceMode === 'HTTP' ? 'HTTP 文件增量轮询' : '目录文件增量轮询',
    endpointLabel: '服务器采集目录', placeholder: '/服务端授权目录/OrtRTD',
    address: '读取 Access MDB 的源表，一个连接器对应一个井眼。',
    credentialLabel: '认证请求头', credentialPlaceholder: 'Bearer 访问令牌，或 Basic 编码凭据',
    credentialHelp: '用于此连接器所有 HTTP 文件地址。无认证要求可留空。',
  }
  if (['CSV', 'EXCEL'].includes(type)) return {
    mode: fileSourceMode === 'HTTP' ? 'HTTP 文件增量轮询' : '目录文件增量轮询',
    endpointLabel: '服务器采集目录', placeholder: '/服务端授权目录/现场测斜',
    address: '采集持续更新或新增的源文件。一个连接器对应一个井眼，目录或地址列表中的文件必须属于该井眼；固定文件仍可在工程项目管理中离线导入。',
    credentialLabel: '认证请求头', credentialPlaceholder: 'Bearer 访问令牌，或 Basic 编码凭据',
    credentialHelp: '用于此连接器所有 HTTP 文件地址的完整 Authorization 值；无认证要求可留空。',
  }
  if (type === 'SQL_SERVER') return {
    mode: '数据库增量轮询',
    address: 'ODBC 连接字符串中的 SERVER 指定数据库主机。本机可用 127.0.0.1，远程填写实际主机；需运行 SQL Server 实例。',
    credentialLabel: 'ODBC连接字符串',
    credentialPlaceholder: 'DRIVER={驱动名};SERVER=主机;DATABASE=数据库;UID=账号;PWD=密码;',
    credentialHelp: '填写完整连接字符串，包含驱动、主机、数据库和认证信息；不能只填写密码。驱动需安装在算法服务所在机器。',
  }
  if (type === 'SQLITE') return {
    mode: '本机数据库增量轮询', endpointLabel: '数据库文件地址',
    placeholder: 'sqlite:///服务端授权目录/数据库.db',
    address: '读取算法服务所在机器的 SQLite 数据库表，支持 .db、.sqlite、.sqlite3。源端持续追加记录时可增量接入；固定数据库快照属于离线资料。',
  }
  if (type === 'WITS_TCP') return {
    mode: 'TCP 持续收流', endpointLabel: 'TCP服务地址', placeholder: 'tcp://主机:端口',
    address: '工程系统主动连接数据发送端，保持 TCP 连接接收 WITS Level 0 ASCII 报文。',
  }
  if (type === 'SERIAL') return {
    mode: '串口持续收流', endpointLabel: '串口设备路径', placeholder: '/dev/ttyUSB0 或 COM3',
    address: '填写算法服务所在机器的串口设备，或指向 /dev/ 设备的有效符号链接。支持 WITS Level 0 ASCII 和 WITS Level 1 LIS 二进制记录；串口固定为 8 数据位、无校验、1 停止位、无流控。',
  }
  const etp = protocol === 'ETP12', soap = protocol === 'SOAP'
  return {
    mode: etp ? 'ETP Store 对象轮询' : soap ? 'SOAP Store 对象轮询' : 'HTTP/XML 资源轮询',
    endpointLabel: etp ? 'ETP服务地址' : soap ? 'Store服务地址' : '轨迹接口地址',
    placeholder: etp ? 'wss://主机:端口/etp' : soap ? 'https://主机:端口/WITSML/Store' : 'https://主机:端口/轨迹接口',
    address: etp ? '使用 ETP 1.2 Store 读取轨迹对象；当前未实现发布订阅推送。' : soap ? '调用 WITSML 1.4.1.1 Store SOAP 接口读取轨迹对象。' : '接口响应为 WITSML 轨迹 XML，URL 无需以 .xml 结尾。当前方式轮询更新；固定文件请使用离线导入。',
    credentialLabel: '认证请求头', credentialPlaceholder: 'Bearer 访问令牌，或 Basic 编码凭据',
    credentialHelp: '填写服务端要求的完整 Authorization 请求头值；无认证要求可留空。',
  }
}
