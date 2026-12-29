// 插件包结构校验探针：用宿主 plugin_manifest 源码解析本包清单
//   g++ -std=c++20 -I <TieHuxer>/src/core probe_manifest.cpp
//     <TieHuxer>/src/core/plugin_manifest.cpp
//     <TieHuxer>/src/core/plugin_json.cpp
//     <TieHuxer>/src/core/plugin_sha256.cpp -o /tmp/probe_manifest
//   /tmp/probe_manifest <plugin-native 目录>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>
#include "plugin_manifest.h"
namespace fs = std::filesystem;
using namespace tiehuxer::core::plugin;
static std::string Read(const fs::path& p) {
  std::ifstream in(p);
  return std::string(std::istreambuf_iterator<char>(in),
                     std::istreambuf_iterator<char>());
}
int main(int argc, char** argv) {
  if (argc < 2) return 2;
  fs::path root = argv[1];
  auto r = ParseManifest(Read(root / "META-INF/program.json"));
  std::cout << "parse_ok=" << r.ok << " errors=" << r.errors.size()
            << " warnings=" << r.warnings.size() << "\n";
  for (auto& e : r.errors) std::cout << "ERR " << e << "\n";
  for (auto& w : r.warnings) std::cout << "WARN " << w << "\n";
  std::cout << "library_known=" << IsKnownBuildTarget("library") << "\n";
  if (!r.ok) return 1;
  // 包内文件 = .rmx 内容（清单/plugin.so/README/resources），
  // 源代码/build.sh/probe 不进包。
  std::vector<std::string> files = {"META-INF/program.json", "plugin.so",
                                    "README.md"};
  for (auto& e : fs::recursive_directory_iterator(root / "resources"))
    if (e.is_regular_file())
      files.push_back(fs::relative(e.path(), root).string());
  auto ferr = ValidateManifestAgainstFiles(r.manifest, files);
  std::cout << "files=" << files.size() << " file_errors=" << ferr.size()
            << "\n";
  for (auto& e : ferr) std::cout << "FERR " << e << "\n";
  std::cout << "fingerprint=" << ContractFingerprint(r.manifest) << "\n";
  std::cout << "tier=" << (r.manifest.tier == Tier::Native ? "native" : "?")
            << " extensions=" << r.manifest.extensions.size()
            << " services=" << r.manifest.services.size()
            << " settings=" << r.manifest.settings.size() << "\n";
  for (auto& s : r.manifest.services) std::cout << "service " << s << "\n";
  for (auto& x : r.manifest.extensions) {
    std::cout << "ext " << x.point << " class=" << x.class_name;
    if (!x.tool.empty()) std::cout << " tool=" << x.tool;
    if (x.has_project_type)
      std::cout << " type=" << x.project_type.identifier << "/"
                << x.project_type.name << "/" << x.project_type.category
                << " build_target=" << x.project_type.build_target
                << " toolchain=" << x.project_type.toolchain
                << " templates=" << x.project_type.templates.size()
                << " fields=" << x.project_type.create_fields.size();
    if (x.has_designer_surface)
      std::cout << " designer_surface=" << x.designer_surface.kind << "/"
                << x.designer_surface.model_dir;
    for (auto& c : x.run_configs)
      std::cout << " run=" << c.id << ":" << c.kind << "/" << c.action
                << "/" << c.build_target << "/" << c.toolchain;
    if (x.has_ui) std::cout << " ui=" << x.ui.id;
    if (x.has_editor)
      std::cout << " editor=" << x.editor.id << " prio=" << x.editor.priority;
    std::cout << "\n";
  }
  // ToJson 往返 + 指纹稳定（批准绑定覆盖新声明面）。
  auto round = ParseManifest(SerializeJson(r.manifest.ToJson()));
  std::cout << "roundtrip_ok=" << round.ok << " fingerprint_stable="
            << (round.ok && ContractFingerprint(round.manifest) ==
                                ContractFingerprint(r.manifest))
            << "\n";
  return ferr.empty() && round.ok ? 0 : 1;
}
