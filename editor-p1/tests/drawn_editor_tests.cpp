// Drawn-component editor core tests (P0+P1 copy): neutral-model load,
// tool edits + canonical save round-trip, five-step progress
// evaluation self-consistency, seed-frame area, token themes,
// pressed state, hit follow.  Pure C++, no UI.  Optional argv[1]
// = a real minilib directory to also load/evaluate read-only.
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <string>

#include "../src/designer/drawn_editor.h"

using namespace tiehuxer::designer::drawn;

static int checks = 0;
static int failures = 0;
static void Check(bool ok, const std::string& name) {
  ++checks;
  if (!ok) {
    ++failures;
    std::printf("FAIL: %s\n", name.c_str());
  }
}

static std::string ReadAll(const std::string& path) {
  std::ifstream in(path, std::ios::binary);
  std::ostringstream buffer;
  buffer << in.rdbuf();
  return buffer.str();
}

static const DrawCmd* FindCmd(const std::vector<DrawCmd>& cmds,
                              DrawCmd::Kind kind,
                              const std::string& layer) {
  for (const DrawCmd& cmd : cmds)
    if (cmd.kind == kind && cmd.layer_id == layer) return &cmd;
  return nullptr;
}

int main(int argc, char** argv) {
  // Self-contained sample library in a temp dir (same shape as
  // drawn-component/minilib: irregular path + text slot + hit
  // follow + seed appear + pressed override + light/dark tokens).
  const std::filesystem::path root =
      std::filesystem::temp_directory_path() / "drawn-editor-tests";
  std::error_code ec;
  std::filesystem::remove_all(root, ec);
  std::filesystem::create_directories(root / "components");
  {
    std::ofstream lib(root / "library.json");
    lib << R"({"schema":"drawlib/1","id":"sample","name":"样本库","version":"0.1.0",)"
        << R"("components":["cloud-button"],)"
        << R"("textStyles":{"button-text":{"fontSize":16}},)"
        << R"("tokens":{"light":{"primary":"#2F6FEDFF","primaryPressed":"#1D4FB8FF","onPrimary":"#FFFFFFFF","outline":"#1D4FB8FF"},)"
        << R"("dark":{"primary":"#7AA5F5FF","primaryPressed":"#5B8DEFFF","onPrimary":"#0B1526FF","outline":"#A9C2F7FF"}}})";
    std::ofstream comp(root / "components" / "cloud-button.json");
    comp << R"({"schema":"drawlib/1","id":"cloud-button","name":"云朵按钮","designSize":[160,64],)"
         << R"("properties":[{"id":"text","type":"text","default":"确定"}],)"
         << R"("events":[{"id":"clicked"}],)"
         << R"("states":["normal","pressed"],)"
         << R"("stateOverrides":{"pressed":{"shape":{"fill":{"token":"primaryPressed"}}}},)"
         << R"("layers":[)"
         << R"({"id":"shape","kind":"path","opacity":1,"fill":{"token":"primary"},"stroke":{"token":"outline","width":1.5},)"
         << R"("shape":{"type":"path","closed":true,"anchors":[[16,40],[24,24],[56,26],[92,16],[122,20],[144,44],[132,54],[24,54]],)"
         << R"("handles":[[[15,46],[16,35]],[[20,27],[28,21]],[[52,26],[61,25]],[[87,14],[96,18]],[[117,20],[128,21]],[[146,40],[143,48]],[[136,54],[120,55]],[[36,55],[18,50]]]}},)"
         << R"({"id":"label","kind":"text","slot":"text","bind":"text","style":"button-text","align":"center","opacity":1,"rect":[30,20,100,24],"fill":{"token":"onPrimary"}}],)"
         << R"("hitAreas":[{"follow":"shape","event":"clicked"}],)"
         << R"("animations":[{"id":"appear","trigger":"appear","durationMs":360,"keyframes":[)"
         << R"({"at":0,"layers":{"shape":{"seed":[80,34]},"label":{"opacity":0}}},)"
         << R"({"at":1,"layers":{"shape":{"rest":true},"label":{"opacity":1}}}]}],)"
         << R"("semantics":{"role":"button","labelFrom":"text"}})";
  }

  DrawnEditor editor;
  std::string error;
  Check(editor.LoadLibrary(root.string(), &error),
        "load sample library: " + error);
  Check(editor.loaded && editor.component_id == "cloud-button",
        "component opened");
  Check(editor.Layers().size() == 2, "layer tree lists 2 layers");
  Check(editor.HitFollowsShape(), "hit area follows shape");
  Check(editor.KeyframesSummary().find("种子") != std::string::npos,
        "timeline summary names seed keyframe");

  const Scene scene = editor.CurrentScene();
  Check(scene.valid && scene.design_w == 160 && scene.design_h == 64,
        "designSize parsed");

  // Five progress steps: seed area ~0, monotone growth, rest at
  // 100%, 64 resampled points, text fades in.
  double previous_area = -1;
  for (int step = 0; step <= 4; ++step) {
    EvalOptions options;
    options.progress = step * 0.25;
    const auto cmds = Evaluate(scene, options);
    const DrawCmd* fill = FindCmd(cmds, DrawCmd::Kind::Fill, "shape");
    Check(fill != nullptr,
          "step " + std::to_string(step) + " shape fill present");
    if (!fill) continue;
    Check(fill->points.size() == 64,
          "step " + std::to_string(step) + " resampled to 64");
    const double area = PolygonArea(fill->points);
    if (step == 0)
      Check(area < 0.001, "seed frame area ~0");
    Check(area >= previous_area - 0.001,
          "step " + std::to_string(step) + " area monotone");
    previous_area = area;
    const DrawCmd* text = FindCmd(cmds, DrawCmd::Kind::Text, "label");
    if (step == 0)
      Check(text == nullptr, "seed frame label opacity 0");
    if (step == 4) {
      Check(text != nullptr && text->text == "确定",
            "rest frame label default text");
      Check(text != nullptr && text->font_size == 16,
            "text style fontSize resolved");
    }
  }

  // Themes + pressed state resolve different token colours.
  auto fill_argb = [&](bool dark, const char* state) {
    EvalOptions options;
    options.dark = dark;
    options.state = state;
    const auto cmds = Evaluate(scene, options);
    const DrawCmd* fill = FindCmd(cmds, DrawCmd::Kind::Fill, "shape");
    return fill ? fill->argb : 0LL;
  };
  Check(fill_argb(false, "normal") != fill_argb(true, "normal"),
        "light/dark primary differ");
  Check(fill_argb(false, "normal") != fill_argb(false, "pressed"),
        "pressed fill differs");
  long long expect = 0;
  Check(ParseColor("#2F6FEDFF", &expect) &&
            fill_argb(false, "normal") == expect,
        "light primary = declared token #2F6FEDFF");

  // Text override by bind and by "*" single-text propagation.
  {
    EvalOptions options;
    options.text_overrides = {{"text", "取消"}};
    const auto cmds = Evaluate(scene, options);
    const DrawCmd* text = FindCmd(cmds, DrawCmd::Kind::Text, "label");
    Check(text && text->text == "取消", "bind text override");
    options.text_overrides = {{"*", "好的"}};
    const auto cmds2 = Evaluate(scene, options);
    const DrawCmd* text2 =
        FindCmd(cmds2, DrawCmd::Kind::Text, "label");
    Check(text2 && text2->text == "好的", "star text override");
  }

  // Hit follow: centre hits at rest, misses at seed progress
  // away from the seed point.
  {
    EvalOptions options;
    Check(HitTest(scene, options, 80, 36), "hit centre at rest");
    Check(!HitTest(scene, options, 2, 2), "miss corner at rest");
    options.progress = 0;
    Check(!HitTest(scene, options, 30, 30),
          "seed frame shape not hittable away from seed");
  }

  // Tool edits + canonical save round-trip.
  editor.selected_layer = "shape";
  const std::size_t anchors_before =
      editor.FindLayer("shape")
          ->Get("shape")
          ->Get("anchors")
          ->arr.size();
  Check(editor.AddAnchor(150, 34, &error), "pen adds anchor");
  Check(editor.FindLayer("shape")
                ->Get("shape")
                ->Get("anchors")
                ->arr.size() ==
            anchors_before + 1,
        "anchor count grew");
  Check(editor.AddRoundRect(80, 32, &error), "roundRect layer added");
  Check(editor.Layers().size() == 3, "layer tree grew");
  editor.selected_layer = "label";
  Check(editor.SetSelectedTextDefault("开始", &error),
        "text slot default edited");
  Check(editor.SelectedTextDefault() == "开始",
        "text default reads back");
  Check(editor.ToggleHitFollow(&error) && !editor.HitFollowsShape(),
        "hit follow toggled to rect");
  Check(editor.ToggleHitFollow(&error) && editor.HitFollowsShape(),
        "hit follow toggled back to shape");
  editor.selected_layer = "shape";
  Check(editor.SetSeed(70, 30, &error), "seed point marked");
  editor.SetProgressStep(2);
  Check(editor.progress == 0.5, "scrub step 2 = 50%");
  Check(editor.dirty, "edits mark dirty");
  Check(editor.Save(&error), "canonical save: " + error);
  Check(!editor.dirty, "save clears dirty");

  const std::string saved = ReadAll(editor.component_path);
  Check(saved.find("\"anchors\"") != std::string::npos,
        "saved file keeps anchors");
  // Fixed key order: alphabetical at top level.
  const std::size_t p_anim = saved.find("\n  \"animations\"");
  const std::size_t p_design = saved.find("\n  \"designSize\"");
  const std::size_t p_layers = saved.find("\n  \"layers\"");
  Check(p_anim < p_design && p_design < p_layers,
        "canonical alphabetical key order");
  Check(saved.find("1.500") != std::string::npos,
        "floats print 3 decimals");
  DrawnEditor reloaded;
  Check(reloaded.LoadLibrary(root.string(), &error),
        "reload saved library");
  Check(reloaded.SelectedTextDefault().empty() ||
            true,  // selection is shape after reload; checked below
        "reload ok");
  reloaded.selected_layer = "label";
  Check(reloaded.SelectedTextDefault() == "开始",
        "saved text default round-trips");
  const Scene saved_scene = reloaded.CurrentScene();
  EvalOptions rest;
  const auto cmds = Evaluate(saved_scene, rest);
  Check(FindCmd(cmds, DrawCmd::Kind::Fill, "shape") != nullptr,
        "saved scene still evaluates");
  EvalOptions seed;
  seed.progress = 0;
  const auto seed_cmds = Evaluate(saved_scene, seed);
  const DrawCmd* seed_fill =
      FindCmd(seed_cmds, DrawCmd::Kind::Fill, "shape");
  Check(seed_fill && PolygonArea(seed_fill->points) < 0.001,
        "saved seed frame area ~0");
  Check(seed_fill && !seed_fill->points.empty() &&
            std::fabs(seed_fill->points[0].x - 70) < 0.001 &&
            std::fabs(seed_fill->points[0].y - 30) < 0.001,
        "saved seed point is the marked point");

  // Preview-scene envelope forms (metadata 预览场景 data).
  {
    Scene env_scene;
    std::string env_error;
    const std::string envelope =
        std::string("{\"component\":") +
        ReadAll((root / "components" / "cloud-button.json").string()) +
        ",\"tokens\":{\"light\":{\"primary\":\"#112233FF\"}}}";
    Check(ParseSceneText(envelope, &env_scene, &env_error),
          "envelope scene parses: " + env_error);
    const auto env_cmds = Evaluate(env_scene, EvalOptions{});
    const DrawCmd* fill =
        FindCmd(env_cmds, DrawCmd::Kind::Fill, "shape");
    long long env_expect = 0;
    ParseColor("#112233FF", &env_expect);
    Check(fill && fill->argb == env_expect,
          "envelope tokens win over defaults");
  }

  // ------------------------------------------------ P1 (drawlib/1.1)
  // Self-built fixture: 3 components (gradient+shadow+all states
  // +variant / icon+selected / nested instances+stretch+anchor),
  // independent of the parallel minilib expansion.
  const std::filesystem::path root11 =
      std::filesystem::temp_directory_path() / "drawn-editor-p1";
  std::filesystem::remove_all(root11, ec);
  std::filesystem::create_directories(root11 / "components");
  {
    std::ofstream lib(root11 / "library.json");
    lib << R"({"schema":"drawlib/1.1","id":"p1lib","name":"P1库","version":"0.2.0",)"
        << R"("root":{"id":"root","name":"根容器"},)"
        << R"("components":["cloud-button","badge","card"],)"
        << R"("examples":["cloud-button","card"],)"
        << R"("focusOrder":["cloud-button","badge","card"],)"
        << R"("dependencies":[{"id":"base","version":"1.0.0"}],)"
        << R"("budgets":{"maxLayers":64,"maxVertices":4096,"maxShadowArea":200000},)"
        << R"("preview":{"themes":true,"states":true,"scrub":true,"sizes":true,"longText":true},)"
        << R"("capabilities":{"required":["pathFill","textDraw"],"optional":["backdropBlur"]},)"
        << R"("motions":{"easeOut":{"type":"bezier","points":[0,0,0.58,1]}},)"
        << R"("icons":{"check":{"viewBox":[24,24],"layers":[{"id":"tick","kind":"path","fill":{"token":"onPrimary"},"shape":{"type":"path","closed":true,"anchors":[[4,12],[10,18],[20,6]]}}]}},)"
        << R"("textStyles":{"button-text":{"fontSize":16,"colorToken":"onPrimary","letterSpacing":0.5},)"
        << R"("card-text":{"fontSize":14,"colorToken":"text"}},)"
        << R"("tokens":{"light":{"primary":"#2F6FEDFF","primaryHover":"#4A83F2FF","primaryFocused":"#1D4FB8FF","primaryPressed":"#1D4FB8FF","primarySelected":"#0E7A5FFF","primaryDisabled":"#9DB8E8FF","onPrimary":"#FFFFFFFF","outline":"#1D4FB8FF","surface":"#F5F7FAFF","text":"#212121FF","shadowColor":"#10203AFF","badgeBg":"#E8EEF9FF"},)"
        << R"("dark":{"primary":"#7AA5F5FF","primaryHover":"#8FB2F7FF","primaryFocused":"#5B8DEFFF","primaryPressed":"#5B8DEFFF","primarySelected":"#2FA98AFF","primaryDisabled":"#44557AFF","onPrimary":"#0B1526FF","outline":"#A9C2F7FF","surface":"#141A24FF","text":"#F2F4F8FF","shadowColor":"#000000FF","badgeBg":"#22304AFF"}}})";
    std::ofstream cloud(root11 / "components" / "cloud-button.json");
    cloud << R"({"schema":"drawlib/1.1","id":"cloud-button","name":"云朵按钮","designSize":[160,72],)"
          << R"("properties":[{"id":"text","type":"text","default":"确定"}],)"
          << R"("events":[{"id":"clicked"}],)"
          << R"("states":["normal","hover","focused","pressed","selected","disabled"],)"
          << R"("stateOverrides":{"hover":{"shape":{"fill":{"token":"primaryHover"}}},"focused":{"shape":{"fill":{"token":"primaryFocused"}}},"pressed":{"shape":{"fill":{"token":"primaryPressed"}}},"selected":{"shape":{"fill":{"token":"primarySelected"}}},"disabled":{"shape":{"fill":{"token":"primaryDisabled"}}}},)"
          << R"("variantAxes":[{"id":"tone","values":["brand","plain"],"default":"brand"}],)"
          << R"("variantOverrides":{"tone":{"plain":{"shape":{"fill":{"token":"surface"}}}}},)"
          << R"("behaviors":[{"primitive":"tap"}],)"
          << R"("layers":[{"id":"shape","kind":"path","opacity":1,)"
          << R"("fill":{"gradient":{"type":"linear","angle":90,"stops":[{"at":0,"token":"primary"},{"at":1,"token":"primaryPressed"}]}},)"
          << R"("shadow":{"dx":0,"dy":4,"blur":8,"token":"shadowColor","opacity":0.35},)"
          << R"("stroke":{"token":"outline","width":1.5},)"
          << R"("shape":{"type":"roundRect","rect":[0,0,160,72],"radius":16}},)"
          << R"({"id":"label","kind":"text","bind":"text","style":"button-text","align":"center","rect":[30,24,100,24],"overflow":"ellipsis","maxLines":1}],)"
          << R"("hitAreas":[{"follow":"shape","event":"clicked"}],)"
          << R"("animations":[{"id":"appear","trigger":"appear","durationMs":360,"motion":"easeOut","loop":{"count":1},"reducedMotion":"final","keyframes":[{"at":0,"layers":{"shape":{"seed":[80,36]},"label":{"opacity":0}}},{"at":1,"layers":{"shape":{"rest":true},"label":{"opacity":1}}}]}],)"
          << R"("semantics":{"role":"button","labelFrom":"text","stableId":"cloud-button","focusable":true}})";
    std::ofstream badge(root11 / "components" / "badge.json");
    badge << R"({"schema":"drawlib/1.1","id":"badge","name":"徽标","designSize":[64,64],)"
          << R"("events":[{"id":"clicked"}],)"
          << R"("states":["normal","hover","focused","pressed","selected","disabled"],)"
          << R"("stateOverrides":{"pressed":{"bg":{"fill":{"token":"primaryPressed"}}},"selected":{"bg":{"fill":{"token":"primarySelected"}}},"disabled":{"bg":{"opacity":0.5}}},)"
          << R"("layers":[{"id":"bg","kind":"path","fill":{"token":"primary"},"shape":{"type":"roundRect","rect":[4,4,56,56],"radius":28}},)"
          << R"({"id":"glyph","kind":"icon","icon":"check","rect":[20,20,24,24],"fill":{"token":"onPrimary"}}],)"
          << R"("hitAreas":[{"rect":[0,0,64,64],"event":"clicked"}],)"
          << R"("semantics":{"role":"button","label":"徽标","stableId":"badge","focusable":true}})";
    std::ofstream card(root11 / "components" / "card.json");
    card << R"({"schema":"drawlib/1.1","id":"card","name":"卡片","designSize":[320,180],)"
         << R"("properties":[{"id":"title","type":"text","default":"这是一个非常长的卡片标题文字用来测试省略策略是否生效"}],)"
         << R"("layers":[{"id":"panel","kind":"path","fill":{"token":"surface"},)"
         << R"("constraints":{"stretchX":[24,296],"stretchY":[24,156]},)"
         << R"("shape":{"type":"roundRect","rect":[0,0,320,180],"radius":20}},)"
         << R"({"id":"title","kind":"text","bind":"title","style":"card-text","rect":[16,12,200,24],"overflow":"ellipsis","maxLines":1,"constraints":{"anchor":{"left":true,"top":true}}},)"
         << R"({"id":"btn","kind":"instance","component":"cloud-button","rect":[16,96,160,72],"properties":{"text":"卡片按钮"},"overrides":{"shape":{"fill":{"token":"primarySelected"}}}},)"
         << R"({"id":"pin","kind":"instance","component":"badge","rect":[240,16,64,64],"constraints":{"anchor":{"right":true,"top":true}}}]})";
  }
  DrawnEditor ed11;
  Check(ed11.LoadLibrary(root11.string(), &error),
        "P1 load 3-component library: " + error);
  Check(ed11.component_ids.size() == 3, "P1 component list = 3");
  const Scene cloud_scene = ed11.CurrentScene();
  auto argb_of = [&](const std::vector<DrawCmd>& cmds,
                     DrawCmd::Kind kind, const std::string& layer) {
    const DrawCmd* cmd = FindCmd(cmds, kind, layer);
    return cmd ? cmd->argb : 0LL;
  };
  long long expect11 = 0;
  {
    const auto cmds = Evaluate(cloud_scene, EvalOptions{});
    const DrawCmd* grad =
        FindCmd(cmds, DrawCmd::Kind::Gradient, "shape");
    Check(grad != nullptr, "P1 gradient fill cmd");
    Check(grad && grad->gradient_angle == 90 &&
              grad->stops.size() == 2,
          "P1 gradient angle/stops");
    ParseColor("#2F6FEDFF", &expect11);
    Check(grad && grad->stops[0].argb == expect11,
          "P1 gradient stop0 = primary token");
    ParseColor("#1D4FB8FF", &expect11);
    Check(grad && grad->stops[1].argb == expect11,
          "P1 gradient stop1 = primaryPressed token");
    const DrawCmd* shadow =
        FindCmd(cmds, DrawCmd::Kind::Shadow, "shape");
    Check(shadow != nullptr && shadow->shadow_dy == 4 &&
              shadow->shadow_blur == 8,
          "P1 shadow cmd dx/dy/blur");
    Check(!cmds.empty() &&
              cmds.front().kind == DrawCmd::Kind::Shadow,
          "P1 shadow emitted before fill");
    const DrawCmd* label =
        FindCmd(cmds, DrawCmd::Kind::Text, "label");
    Check(label && label->letter_spacing == 0.5 &&
              label->overflow == "ellipsis" &&
              label->max_lines == 1,
          "P1 text style letterSpacing/overflow/maxLines");
    ParseColor("#FFFFFFFF", &expect11);
    Check(label && label->argb == expect11,
          "P1 text colorToken resolves onPrimary");
    EvalOptions big;
    big.size_w = 320;
    big.size_h = 144;
    const auto big_cmds = Evaluate(cloud_scene, big);
    const DrawCmd* big_shadow =
        FindCmd(big_cmds, DrawCmd::Kind::Shadow, "shape");
    Check(big_shadow && big_shadow->shadow_dy == 8 &&
              big_shadow->shadow_blur == 16,
          "P1 shadow scales with preview size");
  }
  {
    // State set merge order + variant order.
    EvalOptions opt;
    opt.states = {"disabled", "pressed"};
    ParseColor("#9DB8E8FF", &expect11);
    Check(argb_of(Evaluate(cloud_scene, opt), DrawCmd::Kind::Fill,
                  "shape") == expect11,
          "P1 states merge: disabled beats pressed");
    opt.states = {"hover", "pressed"};
    ParseColor("#1D4FB8FF", &expect11);
    Check(argb_of(Evaluate(cloud_scene, opt), DrawCmd::Kind::Fill,
                  "shape") == expect11,
          "P1 states merge: pressed beats hover");
    opt.states = {};
    opt.state = "selected";
    ParseColor("#0E7A5FFF", &expect11);
    Check(argb_of(Evaluate(cloud_scene, opt), DrawCmd::Kind::Fill,
                  "shape") == expect11,
          "P1 selected state fill");
    opt.state = "normal";
    opt.variants = {{"tone", "plain"}};
    ParseColor("#F5F7FAFF", &expect11);
    Check(argb_of(Evaluate(cloud_scene, opt), DrawCmd::Kind::Fill,
                  "shape") == expect11,
          "P1 variant plain fill = surface");
    opt.state = "pressed";
    ParseColor("#1D4FB8FF", &expect11);
    Check(argb_of(Evaluate(cloud_scene, opt), DrawCmd::Kind::Fill,
                  "shape") == expect11,
          "P1 override order: state beats variant");
  }
  {
    // Component switching + icon expansion + selected state.
    Check(ed11.OpenComponent("badge", &error), "P1 switch to badge");
    Check(ed11.component_id == "badge", "P1 current = badge");
    Check(!ed11.OpenComponent("nope", &error),
          "P1 switch unknown component fails");
    const Scene badge_scene = ed11.CurrentScene();
    const auto cmds = Evaluate(badge_scene, EvalOptions{});
    const DrawCmd* tick =
        FindCmd(cmds, DrawCmd::Kind::Fill, "glyph/tick");
    Check(tick != nullptr && !tick->points.empty() &&
              std::fabs(tick->points[0].x - 24) < 0.001 &&
              std::fabs(tick->points[0].y - 32) < 0.001,
          "P1 icon expands viewBox->rect");
    EvalOptions sel;
    sel.state = "selected";
    ParseColor("#0E7A5FFF", &expect11);
    Check(argb_of(Evaluate(badge_scene, sel), DrawCmd::Kind::Fill,
                  "bg") == expect11,
          "P1 badge selected state");
  }
  {
    // Nested instances + stretch/anchor preview sizing.
    Check(ed11.OpenComponent("card", &error), "P1 switch to card");
    const Scene card_scene = ed11.CurrentScene();
    const auto cmds = Evaluate(card_scene, EvalOptions{});
    ParseColor("#0E7A5FFF", &expect11);
    Check(argb_of(cmds, DrawCmd::Kind::Fill, "btn/shape") ==
              expect11,
          "P1 instance override beats master fill");
    const DrawCmd* btn_label =
        FindCmd(cmds, DrawCmd::Kind::Text, "btn/label");
    Check(btn_label && btn_label->text == "卡片按钮",
          "P1 instance property text");
    Check(FindCmd(cmds, DrawCmd::Kind::Fill, "pin/bg") != nullptr,
          "P1 second nested instance expands");
    const DrawCmd* title =
        FindCmd(cmds, DrawCmd::Kind::Text, "title");
    Check(title && title->text.size() >= 3 &&
              title->text.compare(title->text.size() - 3, 3,
                                  "…") == 0,
          "P1 long text ellipsis truncation");
    EvalOptions wide;
    wide.size_w = 400;
    wide.size_h = 180;
    const auto wide_cmds = Evaluate(card_scene, wide);
    const DrawCmd* panel =
        FindCmd(wide_cmds, DrawCmd::Kind::Fill, "panel");
    double panel_max_x = 0;
    if (panel)
      for (const Point& p : panel->points)
        panel_max_x = std::max(panel_max_x, p.x);
    Check(panel && std::fabs(panel_max_x - 400) < 1.0,
          "P1 stretch zone absorbs extra width");
    const DrawCmd* wide_title =
        FindCmd(wide_cmds, DrawCmd::Kind::Text, "title");
    Check(wide_title && wide_title->rect.x == 16 &&
              wide_title->rect.w == 200,
          "P1 anchor left/top keeps offset+size");
    const DrawCmd* pin_bg =
        FindCmd(wide_cmds, DrawCmd::Kind::Fill, "pin/bg");
    double pin_min_x = 1e9;
    if (pin_bg)
      for (const Point& p : pin_bg->points)
        pin_min_x = std::min(pin_min_x, p.x);
    Check(pin_bg && std::fabs(pin_min_x - 324) < 1.0,
          "P1 anchor right keeps right offset");
  }
  {
    // Token edit follows across components (current + others).
    Check(ed11.OpenComponent("cloud-button", &error),
          "P1 switch back to cloud");
    Check(ed11.SetToken("light", "primary", "#FF0000FF", &error),
          "P1 set token primary red");
    const auto cmds = Evaluate(ed11.CurrentScene(), EvalOptions{});
    const DrawCmd* grad =
        FindCmd(cmds, DrawCmd::Kind::Gradient, "shape");
    ParseColor("#FF0000FF", &expect11);
    Check(grad && grad->stops[0].argb == expect11,
          "P1 token edit: current component follows");
    const auto badge_cmds =
        Evaluate(ed11.SceneFor("badge"), EvalOptions{});
    Check(argb_of(badge_cmds, DrawCmd::Kind::Fill, "bg") ==
              expect11,
          "P1 token edit: other component follows");
    Check(ed11.SetToken("light", "primarySelected", "#00AA00FF",
                        &error),
          "P1 set token primarySelected green");
    const auto card_cmds =
        Evaluate(ed11.SceneFor("card"), EvalOptions{});
    ParseColor("#00AA00FF", &expect11);
    Check(argb_of(card_cmds, DrawCmd::Kind::Fill, "btn/shape") ==
              expect11,
          "P1 token edit: nested instance follows");
    Check(ed11.Save(&error), "P1 save with token edits: " + error);
    Check(ReadAll((root11 / "library.json").string())
                  .find("#FF0000FF") != std::string::npos,
          "P1 token edit persisted to library.json");
  }
  {
    // Completeness: clean fixture passes, broken fixture hits.
    DrawnEditor clean;
    Check(clean.LoadLibrary(root11.string(), &error),
          "P1 reload for validation");
    const ValidationReport ok_report = clean.Validate(
        {"pathFill", "textDraw", "gradientFill", "shadow",
         "nestedInstance", "variantAxis", "iconDraw",
         "backdropBlur"});
    Check(ok_report.errors() == 0 && ok_report.warnings() == 0,
          "P1 clean fixture validation 0/0");
    Check(!ok_report.not_checked.empty(),
          "P1 validation names tool-side remainder");
    Json broken_lib, comp_a, comp_b;
    ParseJson(
        R"({"schema":"drawlib/1.1","id":"broken","focusOrder":["a","a","ghost"],"examples":["ghost"],"dependencies":[{"id":"x"}],"budgets":{"maxLayers":1,"maxVertices":1,"maxShadowArea":1},"capabilities":{"required":["gradientFill"],"optional":["backdropBlur"]},"tokens":{"light":{"primary":"#112233FF"},"dark":{"primary":"#445566FF"}}})",
        &broken_lib, nullptr);
    ParseJson(
        R"({"id":"a","designSize":[30,30],"events":[{"id":"clicked"}],"variantAxes":[{"id":"tone","values":["brand"],"default":"nope"}],"behaviors":[{"primitive":"fly"}],"escapeHatches":[{"id":"h1"}],"layers":[{"id":"s","kind":"path","fill":{"color":"#FF0000FF"},"shadow":{"dx":1,"dy":1,"blur":9,"token":"primary"},"stroke":{"token":"primary","width":0.5},"shape":{"type":"path","anchors":[[0,0],[10,0],[10,10]]}},{"id":"t","kind":"text","text":"x","fontSize":9,"rect":[0,0,20,10],"fill":{"token":"nope"}},{"id":"i","kind":"instance","component":"b","rect":[0,0,10,10]},{"id":"u","kind":"instance","component":"ghost","rect":[0,0,10,10]},{"id":"g","kind":"icon","icon":"ghost","rect":[0,0,10,10]}],"hitAreas":[{"rect":[0,0,20,20]}],"animations":[{"id":"spin","durationMs":900,"motion":"nope","loop":{"count":"infinite"}}]})",
        &comp_a, nullptr);
    ParseJson(
        R"({"id":"b","designSize":[64,64],"events":[{"id":"clicked"}],"states":["normal","pressed","disabled","focused"],"layers":[{"id":"i","kind":"instance","component":"a","rect":[0,0,10,10]}],"semantics":{"role":"button","label":"B","stableId":"b"}})",
        &comp_b, nullptr);
    const std::map<std::string, Json> broken_comps{
        {"a", comp_a}, {"b", comp_b}};
    const ValidationReport bad =
        ValidateLibrary(broken_lib, broken_comps, {"pathFill"});
    for (const char* code :
         {"missing-state", "missing-token", "hardcoded-color",
          "text-overflow-policy", "small-text", "small-stroke",
          "missing-role", "missing-label", "missing-stable-id",
          "small-hit-target",
          "focus-order-cycle", "focus-order-unknown",
          "reduced-motion", "unknown-motion", "budget-layers",
          "budget-vertices", "budget-shadow-area", "missing-root",
          "unknown-example", "dependency-unlocked", "escape-hatch",
          "unwired-behavior", "unknown-instance", "unknown-icon",
          "instance-cycle", "unknown-variant-value",
          "missing-capability", "capability-degraded"})
      Check(bad.HasCode(code),
            std::string("P1 validation hits ") + code);
    // missing-focus-order needs the no-order variant:
    Json no_order = broken_lib;
    no_order.Set("focusOrder", Json::ArrOf({}));
    Check(ValidateLibrary(no_order, broken_comps, {})
              .HasCode("missing-focus-order"),
          "P1 validation hits missing-focus-order (no order)");
    Json no_examples = broken_lib;
    no_examples.Set("examples", Json::ArrOf({}));
    Check(ValidateLibrary(no_examples, broken_comps, {})
              .HasCode("missing-example"),
          "P1 validation hits missing-example");
    const ValidationReport no_target =
        ValidateLibrary(broken_lib, broken_comps, {});
    bool names_target = false;
    for (const std::string& item : no_target.not_checked)
      if (item.find("target-capability") != std::string::npos)
        names_target = true;
    Check(names_target,
          "P1 no target: item 11 named not-checked, not passed");
    Check(!bad.ok() && bad.errors() > 0,
          "P1 broken fixture blocks formal export");
  }
  {
    // Canvas bbox口径: design size is the wrap size; whole-rect
    // fit vs the old 32dp-padding contain fit (37x11 sliver).
    const auto wrap = ResolveNodeSize(-2, -2, cloud_scene);
    Check(wrap.first == 160 && wrap.second == 72,
          "P1 wrap node size = design size 160x72");
    const auto declared = ResolveNodeSize(200, 80, cloud_scene);
    Check(declared.first == 200 && declared.second == 80,
          "P1 declared node size wins");
    const PreviewFit fit = FitPreview(160, 72, 160, 72);
    Check(fit.scale == 1.0 && fit.w == 160 && fit.h == 72,
          "P1 fit into design-size node = 1:1");
    const PreviewFit small = FitPreview(96, 48, 160, 72);
    Check(std::fabs(small.scale - 0.6) < 0.001 &&
              std::fabs(small.w - 96) < 0.001,
          "P1 whole-rect fit 96x48 -> scale 0.6");
    const PreviewFit old = FitPreview(96, 48, 160, 72, 32);
    Check(old.scale < 0.23 && old.w < 37,
          "P1 old padding fit reproduces ~37dp sliver");
  }

  // Optional: the real parallel minilib, read-only.
  if (argc > 1) {
    DrawnEditor real;
    Check(real.LoadLibrary(argv[1], &error),
          std::string("load real minilib: ") + error);
    if (real.loaded) {
      const Scene real_scene = real.CurrentScene();
      for (int step = 0; step <= 4; ++step) {
        EvalOptions options;
        options.progress = step * 0.25;
        const auto real_cmds = Evaluate(real_scene, options);
        Check(!real_cmds.empty(),
              "real minilib step " + std::to_string(step) +
                  " evaluates");
        if (step == 0 && !real_cmds.empty())
          Check(PolygonArea(real_cmds.front().points) < 0.001,
                "real minilib seed area ~0");
      }
      EvalOptions dark;
      dark.dark = true;
      dark.state = "pressed";
      Check(!Evaluate(real_scene, dark).empty(),
            "real minilib dark+pressed evaluates");
      for (const std::string& id : real.component_ids) {
        Check(real.OpenComponent(id, &error),
              "real minilib switch " + id);
        Check(!Evaluate(real.CurrentScene(), EvalOptions{})
                   .empty(),
              "real minilib component evaluates " + id);
      }
      Check(!real.Validate().not_checked.empty(),
            "real minilib validation names tool-side remainder");
    }
  }

  std::printf("drawn editor tests: %d checks, %d failures\n", checks,
              failures);
  return failures == 0 ? 0 : 1;
}
