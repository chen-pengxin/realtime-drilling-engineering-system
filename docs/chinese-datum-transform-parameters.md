# 北京54、西安80、CGCS2000基准转换参数

轨迹归算接口支持在 `reference` 中配置源基准到目标基准的七参数 Helmert 转换。参数必须来自该井区适用的控制网成果或经核验的转换成果；不得把某一地区参数当作全国通用参数。

配置放在源坐标参考对象中：

```json
{
  "coordinate_system": "BEIJING54",
  "crs": "EPSG:21419",
  "datum_transform_to_target": {
    "from_datum": "BEIJING54",
    "to_datum": "CGCS2000",
    "x": 0.0,
    "y": 0.0,
    "z": 0.0,
    "rx": 0.0,
    "ry": 0.0,
    "rz": 0.0,
    "scale": 0.0,
    "convention": "position_vector"
  }
}
```

`x/y/z` 单位为米，`rx/ry/rz` 单位为角秒，`scale` 单位为 ppm。上面数值仅用于说明字段格式，不能用于实际归算。支持的基准标识为 `BEIJING54`、`XIAN80`、`CGCS2000`。每个方向需要与 `from_datum`、`to_datum` 一致的参数；反向转换不能直接复用正向七参数。

源与目标通常需分别提供完整、米制的投影 CRS（包括正确分带或中央经线）。导入时若未声明坐标基准和 CRS，系统按 `BEIJING54` 及 `PROJECT_DEFAULT_BEIJING54_SHARED` 共享投影框架处理，框架内不做基准转换。该默认是项目约定，不代表已识别原始数据真实基准；明确声明的其他基准、CRS 或局部框架不被改写。

显式跨基准转换过程为：源投影坐标反投影、源椭球大地坐标转地心坐标、应用七参数、按目标椭球反算大地坐标、投影到目标 CRS。未提供参数、基准方向不一致或参数无效时，归算失败，不会退回 Ballpark 近似操作。
