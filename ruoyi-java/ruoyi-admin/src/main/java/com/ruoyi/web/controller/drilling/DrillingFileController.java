package com.ruoyi.web.controller.drilling;

import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.StandardCopyOption;
import java.security.DigestInputStream;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

import org.apache.shiro.authz.annotation.RequiresAuthentication;
import org.apache.shiro.authz.annotation.RequiresPermissions;
import org.springframework.core.io.InputStreamResource;
import org.springframework.http.ContentDisposition;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import com.ruoyi.common.config.RuoYiConfig;
import com.ruoyi.common.utils.ShiroUtils;

/** Well-group-scoped file storage, version metadata and download authorization. */
@RestController
@RequestMapping("/api/drilling/well-groups/{wellGroupId}/files")
@RequiresAuthentication
public class DrillingFileController
{
    private static final Set<String> CATEGORIES = Set.of("DATASET", "SURVEY", "MODEL", "REPORT", "TEMPLATE", "OTHER");
    private static final Set<String> EXTENSIONS = Set.of("las", "wits", "lis", "wbp", "sqlite3", "csv", "tsv", "txt", "xlsx", "xls", "sqlite", "db", "xml", "witsml", "json", "py", "zip", "pt", "pth", "onnx", "docx", "doc", "wps", "pdf", "", "asc", "dat", "mwd", "survey", "jpg", "tif", "md");
    private final JdbcTemplate jdbc;
    private final DrillingObjectStorage objectStorage;

    public DrillingFileController(JdbcTemplate jdbc, DrillingObjectStorage objectStorage) {
        this.jdbc = jdbc;
        this.objectStorage = objectStorage;
    }

    @ExceptionHandler(org.springframework.web.server.ResponseStatusException.class)
    public ResponseEntity<Map<String,Object>> conflict(org.springframework.web.server.ResponseStatusException error) {
        return ResponseEntity.status(error.getStatusCode()).body(Map.of("code",error.getStatusCode().value(),"msg",java.util.Objects.requireNonNullElse(error.getReason(),"文件操作被拒绝")));
    }

    @ExceptionHandler(IllegalArgumentException.class)
    public ResponseEntity<Map<String,Object>> invalid(IllegalArgumentException error) {
        return ResponseEntity.unprocessableEntity().body(Map.of("code",422,"msg",java.util.Objects.requireNonNullElse(error.getMessage(),"文件参数无效")));
    }

    @GetMapping
    @RequiresPermissions("drilling:file:list")
    public List<Map<String,Object>> list(@PathVariable Long wellGroupId,
                                         @RequestParam(required=false) String category,
                                         @RequestParam(defaultValue="false") boolean templates)
    {
        requireWellGroupAccess(wellGroupId);
        String normalized = category == null || category.isBlank() ? null : category.toUpperCase(Locale.ROOT);
        return jdbc.queryForList("""
                SELECT file_id, well_group_id, file_category, business_type, original_name, display_name, object_key, content_type,
                       file_size, sha256, edition_no, system_name, file_format, is_template, status, create_by, create_time
                  FROM @@FILE_SQL_FILES@@ data_file
                 WHERE well_group_id=? AND status='ACTIVE' AND (? IS NULL OR file_category=?)
                   AND is_template=?
                 ORDER BY create_time DESC, file_id DESC
                """ .replace("@@FILE_SQL_FILES@@",FileSql.FILES), wellGroupId, normalized, normalized, templates ? "1" : "0");
    }

    @PostMapping
    @RequiresPermissions("drilling:file:upload")
    @Transactional
    public Map<String,Object> upload(@PathVariable Long wellGroupId, @RequestPart("file") MultipartFile file,
                                     @RequestParam(defaultValue="DATASET") String category,
                                     @RequestParam(required=false) String businessType,
                                     @RequestParam(required=false) Long parentFileId,
                                     @RequestParam(defaultValue="false") boolean template) throws IOException
    {
        requireWellGroupRole(wellGroupId, "OWNER", "ENGINEER");
        if (file == null || file.isEmpty()) throw new IllegalArgumentException("file is empty");
        String group = category.trim().toUpperCase(Locale.ROOT);
        if (!CATEGORIES.contains(group)) throw new IllegalArgumentException("unsupported file category");
        String originalName = safeName(file.getOriginalFilename());
        String extension = extension(originalName);
        if (!EXTENSIONS.contains(extension)) throw new IllegalArgumentException("unsupported file extension: " + extension);
        Map<String,Object> parent = null;
        if (parentFileId != null)
        {
            parent = jdbc.query("SELECT file_id, well_group_id, file_category, original_name, version_no FROM "+FileSql.FILES+" data_file WHERE file_id=? AND "+FileSql.inGroup("data_file")+" AND status='ACTIVE'",
                    rs -> rs.next() ? Map.of("fileId", rs.getLong("file_id"), "category", rs.getString("file_category"), "name", rs.getString("original_name"), "version", rs.getInt("version_no")) : null,
                    parentFileId, wellGroupId);
            if (parent == null) throw new IllegalArgumentException("parent file is not accessible in this field");
            if (!group.equals(parent.get("category"))) throw new IllegalArgumentException("file versions must keep the same category");
        }

        Path fieldRoot = Path.of(RuoYiConfig.getProfile(), "drilling-files", String.valueOf(wellGroupId)).toAbsolutePath().normalize();
        Files.createDirectories(fieldRoot);
        Path temporary = Files.createTempFile(fieldRoot, ".upload-", ".tmp");
        String hash;
        try
        {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            try (InputStream source = file.getInputStream(); DigestInputStream hashing = new DigestInputStream(source, digest))
            {
                Files.copy(hashing, temporary, StandardCopyOption.REPLACE_EXISTING);
            }
            hash = HexFormat.of().formatHex(digest.digest());
        }
        catch (NoSuchAlgorithmException impossible) { Files.deleteIfExists(temporary); throw new IllegalStateException("SHA-256 is unavailable", impossible); }

        String storedName = UUID.randomUUID() + "." + extension;
        Path destination = fieldRoot.resolve(storedName).normalize();
        if (!destination.startsWith(fieldRoot)) { Files.deleteIfExists(temporary); throw new IllegalArgumentException("invalid file path"); }
        // Some Windows volumes (and a number of network-mounted development
        // directories) do not implement an atomic rename.  Keep the atomic
        // path where it is available, but do not make an otherwise valid
        // upload fail solely because the filesystem lacks that capability.
        try
        {
            Files.move(temporary, destination, StandardCopyOption.ATOMIC_MOVE);
        }
        catch (AtomicMoveNotSupportedException ex)
        {
            Files.move(temporary, destination, StandardCopyOption.REPLACE_EXISTING);
        }
        String objectKey = "drilling-files/" + wellGroupId + "/" + storedName;
        // Keep the profile copy for local development and disaster recovery,
        // while uploading the same immutable key to MinIO when configured.
        // A failed object upload aborts the metadata transaction and removes
        // the local temporary object so callers never receive a false success.
        if (objectStorage.enabled())
        {
            try (InputStream content = Files.newInputStream(destination))
            {
                objectStorage.put(objectKey, content, Files.size(destination), file.getContentType());
            }
            catch (IOException ex)
            {
                Files.deleteIfExists(destination);
                // A failed/timeouted PUT may have reached MinIO just before
                // the client observed the error.  Best-effort removal keeps
                // the immutable object namespace aligned with data_file.
                try { objectStorage.remove(objectKey); }
                catch (IOException cleanup) { ex.addSuppressed(cleanup); }
                throw ex;
            }
        }
        int version = parent == null ? 1 : ((Number) parent.get("version")).intValue() + 1;
        try
        {
            jdbc.update("""
                    INSERT INTO data_file(well_group_id, owner_user_id, file_category, business_type, original_name,
                        object_key, content_type, file_size, sha256, edition_no, system_name, file_format, is_template,
                        status, file_status, create_by)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?, 'ACTIVE',?,?)
                    """, wellGroupId, ShiroUtils.getUserId(), group, businessType, originalName, objectKey,
                    file.getContentType(), Files.size(destination), hash, version, originalName+" ["+UUID.randomUUID().toString().substring(0,8)+"]", extension,
                    template ? "1" : "0", Set.of("DATASET", "SURVEY").contains(group) ? "DRAFT" : "ACTIVE", ShiroUtils.getLoginName());
        }
        catch (RuntimeException ex)
        {
            Files.deleteIfExists(destination);
            if (objectStorage.enabled())
            {
                try { objectStorage.remove(objectKey); }
                catch (IOException cleanup) { ex.addSuppressed(cleanup); }
            }
            throw ex;
        }
        return jdbc.queryForMap("SELECT file_id, well_group_id, file_category, business_type, original_name, display_name, content_type, file_size, sha256, edition_no, system_name, file_format, is_template, status, create_by, create_time FROM "+FileSql.FILES+" data_file WHERE object_key=?", objectKey);
    }

    @GetMapping("/{fileId}/download")
    @RequiresPermissions("drilling:file:list")
    public ResponseEntity<InputStreamResource> download(@PathVariable Long wellGroupId, @PathVariable Long fileId) throws IOException
    {
        requireWellGroupAccess(wellGroupId);
        Map<String,Object> row = jdbc.queryForMap("SELECT original_name, object_key, content_type FROM "+FileSql.FILES+" data_file WHERE file_id=? AND "+FileSql.inGroup("data_file")+" AND status='ACTIVE'", fileId, wellGroupId);
        // Ownership can be corrected without moving immutable archived bytes.
        // The exact file/field authorization above remains authoritative.
        Path root = Path.of(RuoYiConfig.getProfile(), "drilling-files").toAbsolutePath().normalize();
        Path file = Path.of(RuoYiConfig.getProfile()).resolve(String.valueOf(row.get("object_key"))).toAbsolutePath().normalize();
        String objectKey = String.valueOf(row.get("object_key"));
        String contentType = row.get("content_type") == null ? MediaType.APPLICATION_OCTET_STREAM_VALUE : String.valueOf(row.get("content_type"));

        // MinIO is the primary source when configured.  If a local recovery
        // copy exists, retain it as a transparent fallback during a storage
        // outage so old development installations remain usable.
        if (objectStorage.enabled())
        {
            try
            {
                DrillingObjectStorage.RemoteObject remote = objectStorage.get(objectKey);
                if (remote != null)
                {
                    String remoteType = remote.contentType() == null || remote.contentType().isBlank() ? contentType : remote.contentType();
                    return ResponseEntity.ok().header(HttpHeaders.CONTENT_DISPOSITION,
                                    ContentDisposition.attachment().filename(String.valueOf(row.get("original_name")), java.nio.charset.StandardCharsets.UTF_8).build().toString())
                            .contentType(parseMediaType(remoteType)).contentLength(remote.size())
                            .body(new InputStreamResource(remote.stream()));
                }
            }
            catch (IOException ignored)
            {
                // Fall through to the local recovery copy below.
            }
        }
        if (!file.startsWith(root) || !Files.isRegularFile(file)) throw new IllegalArgumentException("file content is missing");
        return ResponseEntity.ok().header(HttpHeaders.CONTENT_DISPOSITION,
                        ContentDisposition.attachment().filename(String.valueOf(row.get("original_name")), java.nio.charset.StandardCharsets.UTF_8).build().toString())
                .contentType(parseMediaType(contentType)).contentLength(Files.size(file))
                .body(new InputStreamResource(Files.newInputStream(file)));
    }

    /** Read an authorized immutable source object for an internal export. */
    public byte[] readBytes(Long wellGroupId, Long fileId) throws IOException
    {
        ResponseEntity<InputStreamResource> response = download(wellGroupId, fileId);
        InputStreamResource resource = response.getBody();
        if (resource == null) throw new IOException("file content is missing");
        try (InputStream input = resource.getInputStream())
        {
            return input.readAllBytes();
        }
    }

    @DeleteMapping("/{fileId}")
    @RequiresPermissions("drilling:file:remove")
    @ResponseStatus(org.springframework.http.HttpStatus.NO_CONTENT)
    public void archive(@PathVariable Long wellGroupId, @PathVariable Long fileId)
    {
        requireWellGroupRole(wellGroupId, "OWNER", "ENGINEER");
        Map<String, Object> row = jdbc.query("SELECT object_key FROM "+FileSql.FILES+" data_file WHERE file_id=? AND "+FileSql.inGroup("data_file")+" AND status='ACTIVE'",
                rs -> rs.next() ? Map.of("objectKey", rs.getString(1)) : null, fileId, wellGroupId);
        if (row == null) return;
        EngineeringUsageGuard.requireFileUnused(jdbc,fileId);
        jdbc.update("UPDATE data_file SET status='DELETED',file_status='DELETED',updated_at=NOW() WHERE file_id=? AND status='ACTIVE'",fileId);
        jdbc.update("DELETE FROM drilling_file_parse_cache WHERE file_id=?",fileId);
        // Original bytes are retained for recovery and historical traceability.
    }

    private void requireWellGroupAccess(Long wellGroupId)
    {
        com.ruoyi.framework.security.DrillingDataScope.current().requireAccess(wellGroupId);
    }

    private void requireWellGroupRole(Long wellGroupId, String... roles)
    {
        com.ruoyi.framework.security.DrillingDataScope.current().requireRole(wellGroupId, roles);
    }

    static String safeName(String input)
    {
        if (input == null) throw new IllegalArgumentException("原始文件名不能为空");
        String base = input.replace('\\', '/');
        base = base.substring(base.lastIndexOf('/') + 1);
        if (base.isBlank() || base.equals(".") || base.equals("..") || base.chars().anyMatch(c -> c < 32 || c == 127))
            throw new IllegalArgumentException("原始文件名无效");
        if (base.length() > 255) throw new IllegalArgumentException("原始文件名不能超过255个字符");
        return base;
    }

    static String validateDisplayName(String name) {
        if (name == null || name.isBlank()) return null;
        String value = name.strip();
        if (value.length() > 255 || value.chars().anyMatch(c -> c < 32 || c == 127))
            throw new IllegalArgumentException("系统名称不能超过255个字符，且不能包含控制字符");
        return value;
    }

    @PutMapping("/{fileId}/display-name")
    @RequiresPermissions("drilling:file:upload")
    @Transactional
    public Map<String,Object> renameDisplayName(@PathVariable Long wellGroupId, @PathVariable Long fileId,
                                                @RequestBody Map<String,Object> body) {
        requireWellGroupRole(wellGroupId,"OWNER","ENGINEER");
        if (!body.containsKey("expectedDisplayName")) throw new IllegalArgumentException("请先刷新文件名称");
        var rows=jdbc.queryForList("SELECT file_id,original_name,system_name,node_id,edition_no FROM "+FileSql.FILES+" f WHERE file_id=? AND "+FileSql.inGroup("f")+" AND status='ACTIVE'",fileId,wellGroupId);
        if(rows.isEmpty())throw new IllegalArgumentException("文件不属于当前井组或已归档");
        var row=rows.get(0);
        jdbc.queryForList("SELECT file_id FROM data_file WHERE file_id=? FOR UPDATE",fileId);
        String previous=jdbc.queryForObject("SELECT system_name FROM data_file WHERE file_id=?",String.class,fileId);
        if(!java.util.Objects.equals(previous,body.get("expectedDisplayName")))throw new org.springframework.web.server.ResponseStatusException(org.springframework.http.HttpStatus.CONFLICT,"系统名称已更新，请刷新后重试");
        String name=validateDisplayName(java.util.Objects.toString(body.get("displayName"),""));
        if(name==null)throw new IllegalArgumentException("文件名称不能为空");
        var node=SourceRegistryController.id(row.get("node_id"));FileMetadata.lock(jdbc,node);
        Integer count=jdbc.queryForObject("SELECT COUNT(*) FROM "+FileSql.FILES+" f WHERE node_id=? AND system_name=? AND file_id<>?",Integer.class,node,name,fileId);
        if(count>0)throw new org.springframework.web.server.ResponseStatusException(org.springframework.http.HttpStatus.CONFLICT,"同一工程层级的文件系统名称已存在");
        jdbc.update("UPDATE data_file SET system_name=?,updated_at=NOW() WHERE file_id=?",name,fileId);
        jdbc.update("INSERT INTO drilling_operation_log(well_group_id,user_id,action,resource_type,resource_id,detail_json) VALUES(?,?,'RENAME_FILE_DISPLAY','FILE',?,?)",wellGroupId,ShiroUtils.getUserId(),fileId,com.alibaba.fastjson.JSON.toJSONString(Map.of("previousDisplayName",previous,"displayName",name)));
        return Map.of("file_id",fileId,"document_id",fileId,"original_name",row.get("original_name"),"display_name",name);
    }

    private static String extension(String name) { int dot = name.lastIndexOf('.'); return dot < 0 ? "" : name.substring(dot + 1).toLowerCase(Locale.ROOT); }
    private static MediaType parseMediaType(String value) { try { return MediaType.parseMediaType(value); } catch (IllegalArgumentException e) { return MediaType.APPLICATION_OCTET_STREAM; } }
}
