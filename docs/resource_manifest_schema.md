# Taishan V3 资源清单规范

版本：1.0.0-draft
状态：待 ABC 确认

## 1. 存储规则

Git 保存代码、规范及获准共享的小型数据。
DEM、瓦片、高清照片及拓片独立交付。
本地资源目录：local_resources/。
禁止提交密钥、Token 和私人凭据。

## 2. 通用字段

resource_id、resource_type、version、
relative_path、url、bytes、sha256、
source、license、rights_status、
credit、owner、processing。

relative_path 和 url 至少提供一个。
文件记录实际大小及 SHA256。
瓦片集使用包级校验值及文件清单。

## 3. 地形资源

bounds、crs、resolution、resolution_unit、
vertical_datum、encoding、minzoom、maxzoom。

bounds 顺序为 west,south,east,north。
网页范围采用 WGS84 经纬度。
保留原始坐标系及真实垂直基准。

## 4. 专题图层

layer_id、type、units、legend、
parameters、bounds、crs、limitations。

分析需保留来源、方法、参数及局限性。

## 5. 文化媒体

media_id、source_id、inscription_id、
media_type、evidence_source_id、credit。

media_type 为 photo 或 rubbing。
inscription_id 允许为 null。
版权未知不等于允许公开发布。

## 6. 验收

资源 ID 唯一。
路径有效且安全。
大小和 SHA256 匹配。
来源和许可完整。
格式与渲染器兼容。
公开部署前核查 CORS、MIME 和使用许可。

机器可读规范：
docs/contracts/resource_manifest.schema.json

Schema 不替代实际文件与许可验证。
