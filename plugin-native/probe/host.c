/* qemu dlopen 契约探针（仿 Aster tools/check-t-native-plugin.sh
   orighost）：驱动 plugin.so 的 query/menu_action/toolchain_build，
   宿主回调记录 progress/diagnostics。argv[1]=plugin.so，
   argv[2]=示例工程绝对路径（模型/library.json 在内）。 */
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>
typedef struct { int abi_version; const char* id; } Info;
typedef struct {
  int abi_version;
  int (*call)(const char*, const char*, char*, int);
} Host;
static const char* g_project = "";
static int seen_progress = 0, seen_diag = 0;
static int host_call(const char* op, const char* params, char* out, int cap) {
  if (strcmp(op, "project.info") == 0) {
    snprintf(out, cap,
             "{\"name\":\"示例工程\",\"type\":\"tiehuxer.ui-design\","
             "\"path\":\"%s\"}", g_project);
  } else if (strcmp(op, "project.settings") == 0) {
    snprintf(out, cap, "{\"settings\":{}}");
  } else if (strcmp(op, "progress.report") == 0) {
    seen_progress++;
    printf("HOST progress %s\n", params);
    snprintf(out, cap, "{}");
  } else if (strcmp(op, "diagnostics.report") == 0 ||
             strcmp(op, "diagnostics.notify") == 0) {
    seen_diag++;
    printf("HOST %s %s\n", op, params);
    snprintf(out, cap, "{}");
  } else {
    snprintf(out, cap, "host: unexpected op %s", op);
    return 7;
  }
  return 0;
}
static int checks = 0;
static char out[65536] = "";
#define CHECK(cond, msg) do { checks++; if (!(cond)) { \
  fprintf(stderr, "FAIL probe: %s (out=%s)\n", msg, out); return 1; } \
  printf("PASS probe: %s\n", msg); } while (0)
int main(int argc, char** argv) {
  setvbuf(stdout, NULL, _IOLBF, 0);
  if (argc < 3) return 2;
  g_project = argv[2];
  void* h = dlopen(argv[1], RTLD_NOW);
  if (!h) { fprintf(stderr, "dlopen: %s\n", dlerror()); return 1; }
  const Info* (*query)(void) = (void*)dlsym(h, "tiehuxer_native_query_v1");
  int (*call)(const char*, const char*, char*, int) =
      (void*)dlsym(h, "tiehuxer_native_call_v1");
  void (*set_host)(const Host*) = (void*)dlsym(h, "tiehuxer_native_set_host_v1");
  CHECK(query && call && set_host, "dlsym contract three symbols");
  const Info* info = query();
  CHECK(info && strcmp(info->id, "tiehuxer.ui-designer") == 0, "query id");
  Host host = {1, host_call};
  set_host(&host);
  char params[8192];
  const char* settings =
      "\"settings\":{\"export_dir\":\"导出\","
      "\"validate_on_export\":true,\"default_theme\":\"跟随系统\"}";
  /* menu/custom validate：直读模型基本检查通过 */
  snprintf(params, sizeof params,
           "{\"qualified_id\":\"tiehuxer.ui-designer/validate\","
           "\"class_name\":\"UI设计工程管理\","
           "\"project_type\":\"tiehuxer.ui-design\",%s}", settings);
  int rc = call("menu_action", params, out, sizeof out);
  printf("OUT validate %s\n", out);
  CHECK(rc == 0 && strstr(out, "完整性基本检查通过") != NULL,
        "menu validate 基本检查通过");
  /* custom preview */
  snprintf(params, sizeof params,
           "{\"qualified_id\":\"tiehuxer.ui-designer/preview\","
           "\"class_name\":\"UI设计工程管理\","
           "\"project_type\":\"tiehuxer.ui-design\",%s}", settings);
  rc = call("menu_action", params, out, sizeof out);
  printf("OUT preview %s\n", out);
  CHECK(rc == 0 && strstr(out, "预览在设计器面内") != NULL,
        "custom preview 说明");
  /* menu export 说明（真导出走工具链） */
  snprintf(params, sizeof params,
           "{\"qualified_id\":\"tiehuxer.ui-designer/export\","
           "\"class_name\":\"UI设计工程管理\","
           "\"project_type\":\"tiehuxer.ui-design\",%s}", settings);
  rc = call("menu_action", params, out, sizeof out);
  printf("OUT export-menu %s\n", out);
  CHECK(rc == 0 && strstr(out, "导出请用运行配置") != NULL,
        "menu export 说明指向运行配置");
  /* 未知动作具名 */
  rc = call("menu_action",
            "{\"qualified_id\":\"tiehuxer.ui-designer/nope\","
            "\"class_name\":\"UI设计工程管理\",\"settings\":{}}",
            out, sizeof out);
  CHECK(rc == 0 && strstr(out, "未知动作") != NULL, "未知动作具名");
  /* toolchain 导出：占位核心具名失败 / 整合核心成功产绳包，
     二者必居其一，不假装。 */
  snprintf(params, sizeof params,
           "{\"tool\":\"drawlib-export\",\"class_name\":\"绳包导出工具链\","
           "\"build_target\":\"library\",\"action\":\"build_only\","
           "\"kind\":\"release\",\"release\":true,"
           "\"config_id\":\"tiehuxer.ui-designer/export\","
           "\"config_title\":\"导出绳包\","
           "\"project\":{\"name\":\"示例工程\","
           "\"type\":\"tiehuxer.ui-design\",\"path\":\"%s\","
           "\"package_name\":\"\"},"
           "\"output_dir\":\"%s/build/toolchain-drawlib-export\","
           "\"output_rel_path\":\"build/toolchain-drawlib-export\","
           "\"entry_file\":\"\",\"sources\":[\"模型/library.json\"],%s}",
           g_project, g_project, settings);
  rc = call("toolchain_build", params, out, sizeof out);
  printf("OUT toolchain %s\n", out);
  CHECK(rc == 0, "toolchain_build rc=0");
  int placeholder = strstr(out, "\"ok\":false") != NULL &&
                    strstr(out, "导出器核心未整合") != NULL;
  int exported = strstr(out, "\"ok\":true") != NULL &&
                 strstr(out, "绳包已导出") != NULL &&
                 strstr(out, "\"output_path\":\"导出/") != NULL;
  CHECK(placeholder || exported,
        placeholder ? "toolchain 占位核心具名失败（未整合）"
                    : "toolchain 导出成功 output_path=导出/绳包/…");
  printf("TOOLCHAIN_RESULT %s\n", placeholder ? "placeholder" : "exported");
  CHECK(seen_progress > 0, "progress 回调到达宿主");
  /* export_dir 逃逸具名拒绝 */
  snprintf(params, sizeof params,
           "{\"tool\":\"drawlib-export\",\"class_name\":\"绳包导出工具链\","
           "\"build_target\":\"library\",\"action\":\"build_only\","
           "\"project\":{\"name\":\"示例工程\","
           "\"type\":\"tiehuxer.ui-design\",\"path\":\"%s\"},"
           "\"output_dir\":\"%s/build/toolchain-drawlib-export\","
           "\"sources\":[],"
           "\"settings\":{\"export_dir\":\"../逃逸\","
           "\"validate_on_export\":true}}",
           g_project, g_project);
  rc = call("toolchain_build", params, out, sizeof out);
  printf("OUT toolchain-escape %s\n", out);
  CHECK(rc == 0 && strstr(out, "\"ok\":false") != NULL &&
        strstr(out, "不逃逸工程") != NULL, "export_dir 逃逸具名拒绝");
  /* 未知工具具名拒绝 */
  rc = call("toolchain_build",
            "{\"tool\":\"nope\",\"class_name\":\"绳包导出工具链\","
            "\"sources\":[],\"settings\":{}}", out, sizeof out);
  CHECK(rc == 0 && strstr(out, "\"ok\":false") != NULL &&
        strstr(out, "未知工具标识") != NULL, "未知工具具名拒绝");
  printf("probe checks: %d progress=%d diag=%d\n", checks,
         seen_progress, seen_diag);
  return 0;
}
