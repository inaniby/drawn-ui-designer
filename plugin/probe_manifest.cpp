#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>
#include "plugin_manifest.h"
#include "plugin_script.h"
namespace fs = std::filesystem;
using namespace tiehuxer::core::plugin;
static std::string Read(const fs::path& p){std::ifstream in(p);return std::string(std::istreambuf_iterator<char>(in),std::istreambuf_iterator<char>());}
int main(int argc,char**argv){
  fs::path root=argv[1];
  auto r=ParseManifest(Read(root/"META-INF/program.json"));
  std::cout<<"parse_ok="<<r.ok<<" errors="<<r.errors.size()<<" warnings="<<r.warnings.size()<<"\n";
  for(auto&e:r.errors)std::cout<<"ERR "<<e<<"\n";
  for(auto&w:r.warnings)std::cout<<"WARN "<<w<<"\n";
  if(!r.ok)return 1;
  std::vector<std::string> files;
  for(auto&e:fs::recursive_directory_iterator(root)) if(e.is_regular_file()) files.push_back(fs::relative(e.path(),root).string());
  auto ferr=ValidateManifestAgainstFiles(r.manifest,files);
  std::cout<<"files="<<files.size()<<" file_errors="<<ferr.size()<<"\n";
  for(auto&e:ferr)std::cout<<"FERR "<<e<<"\n";
  std::cout<<"fingerprint="<<ContractFingerprint(r.manifest)<<"\n";
  std::cout<<"extensions="<<r.manifest.extensions.size()<<" services="<<r.manifest.services.size()<<" settings="<<r.manifest.settings.size()<<"\n";
  for(auto&x:r.manifest.extensions){
    std::cout<<"ext "<<x.point<<" class="<<x.class_name;
    if(x.has_project_type)std::cout<<" type="<<x.project_type.identifier<<"/"<<x.project_type.name<<"/"<<x.project_type.category<<" templates="<<x.project_type.templates.size()<<" fields="<<x.project_type.create_fields.size();
    if(!x.run_configs.empty()){std::cout<<" run_configs=";for(auto&c:x.run_configs)std::cout<<c.id<<":"<<c.kind<<"/"<<c.action<<",";}
    if(x.has_ui)std::cout<<" ui="<<x.ui.id;
    if(x.has_editor)std::cout<<" editor="<<x.editor.id<<" prio="<<x.editor.priority;
    std::cout<<"\n";
  }
  // script compile + invoke each dispatch path with fake host
  std::string src=Read(root/"main.t");
  auto c=script::CompileScript(src);
  std::cout<<"script_compile_ok="<<c.ok<<" errors="<<c.errors.size()<<"\n";
  for(auto&e:c.errors)std::cout<<"SERR "<<e<<"\n";
  if(!c.ok)return 1;
  auto verr=script::VerifyBytecode(*c.program);
  std::cout<<"bytecode_errors="<<verr.size()<<"\n";
  for(auto&e:verr)std::cout<<"BERR "<<e<<"\n";
  std::string lib=Read(root/"resources/templates/example/library.json");
  // substitute placeholders like host create would
  auto sub=[&](std::string s){for(auto [k,v]:{std::pair<std::string,std::string>{"{{library_name}}","示例库"},{"{{library_id}}","example-lib"}}){size_t p;while((p=s.find(k))!=std::string::npos)s.replace(p,k.size(),v);}return s;};
  lib=sub(lib);
  for(std::string action:{"tiehuxer.ui-designer/validate","tiehuxer.ui-designer/export","tiehuxer.ui-designer/preview-info",""}){
    script::ScriptRuntime rt;
    auto lr=rt.LoadOrReplace("tiehuxer.ui-designer",src,{"tiehuxer.host.diagnostics","tiehuxer.host.workspace","tiehuxer.host.project"});
    if(!lr.ok){std::cout<<"load fail\n";return 1;}
    std::vector<std::string> notes;
    script::HostCallHandler h=[&](int fn,const std::vector<script::Value>& args,script::Value* out,std::string* err)->bool{
      *out=script::Value::Int(0);
      auto txt=[&](size_t i){return i<args.size()?args[i].text:std::string{};};
      switch(fn){
        case 1:case 2:case 3:case 14: notes.push_back(txt(0)); return true;
        case 18:case 19:case 20: notes.push_back(txt(1)); return true;
        case 4: *out=script::Value::Text(txt(0)=="export_dir"?"导出":"跟随系统"); return true;
        case 5: *out=script::Value::Int(0); return true;
        case 6: *out=script::Value::Logic(true); return true;
        case 10: *out=script::Value::Text("示例工程"); return true;
        case 11: *out=script::Value::Text("tiehuxer.ui-design"); return true;
        case 15: if(txt(0)=="模型/library.json"){*out=script::Value::Text(lib);}else{*err="读取失败："+txt(0);return false;} return true;
        case 26: *out=script::Value::Text(action); return true;
        default: *err="未实现 fn "+std::to_string(fn); return false;
      }};
    auto inv=rt.Invoke("tiehuxer.ui-designer","UI设计工程管理","菜单动作",{},h);
    std::cout<<"invoke action=["<<action<<"] ok="<<inv.ok<<" steps="<<inv.steps<<" notes="<<notes.size()<<(inv.ok?"":" msg="+inv.message)<<"\n";
    for(auto&n:notes)std::cout<<"  NOTE "<<n.substr(0,120)<<"\n";
    if(!inv.ok)return 1;
  }
  return ferr.empty()&&verr.empty()?0:1;
}
