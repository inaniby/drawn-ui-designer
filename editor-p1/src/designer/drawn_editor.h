// Drawn-component editor core (P1 copy, DESIGN.md §8; P1-REPORT
// §0 contract drawlib/1.1): neutral-model load/save, scene
// evaluation and tool
// state for the designer draw mode + actual-scene preview.  Pure
// C++, no HuxerUI: host-testable (tests/drawn_editor_tests.cpp).
// The editor only reads/writes the neutral model; evaluation
// follows the shared口径: path flatten + arc-length resample to
// 64 points, seed keyframe = all points at the seed, progress
// interpolation between keyframes, tokens resolved per theme.
#pragma once

#include <cstddef>
#include <map>
#include <string>
#include <utility>
#include <vector>

namespace tiehuxer::designer::drawn {

// ------------------------------------------------------------ JSON
// Order-preserving JSON value; canonical output sorts keys
// alphabetically (fixed key order, matching the model tool) and
// prints non-integer numbers with 3 decimals.
struct Json {
  enum class Kind { Null, Bool, Num, Str, Arr, Obj };
  Kind kind = Kind::Null;
  bool boolean = false;
  double num = 0.0;
  bool num_is_int = false;
  std::string str;
  std::vector<Json> arr;
  std::vector<std::pair<std::string, Json>> obj;

  static Json BoolOf(bool v);
  static Json IntOf(long long v);
  static Json NumOf(double v);
  static Json StrOf(std::string v);
  static Json ArrOf(std::vector<Json> v = {});
  static Json ObjOf(
      std::vector<std::pair<std::string, Json>> v = {});

  const Json* Get(const char* key) const;
  Json* GetMut(const char* key);
  void Set(const std::string& key, Json value);
  std::string Text(const char* key,
                   const std::string& fallback = "") const;
  double Num(const char* key, double fallback = 0.0) const;
  bool BoolOr(const char* key, bool fallback = false) const;
  bool IsObj() const { return kind == Kind::Obj; }
  bool IsArr() const { return kind == Kind::Arr; }
};

bool ParseJson(const std::string& text, Json* out,
               std::string* error = nullptr);
std::string CanonicalJson(const Json& value);

// ------------------------------------------------------------ scene
struct Point {
  double x = 0.0;
  double y = 0.0;
};
struct Rect {
  double x = 0.0;
  double y = 0.0;
  double w = 0.0;
  double h = 0.0;
};

// A component plus the envelope that carries its tokens/styles
// (library.json, or a preview-scene envelope from metadata).
struct Scene {
  Json component;  // component object (id/designSize/layers/...)
  // Library envelope: tokens/textStyles/icons/motions/...; may
  // be Null for a bare component.
  Json envelope;
  // Sibling components by id (nested-instance expansion, P1).
  // Filled from envelope "components" (object map or array of
  // component objects) and always contains `component` itself.
  std::map<std::string, Json> components;
  std::string id;
  double design_w = 0.0;
  double design_h = 0.0;
  bool valid = false;
};

// Accepts a bare component object or an envelope
// {component:{...}, tokens/themes/textStyles:{...}}.
bool ParseScene(const Json& root, Scene* out,
                std::string* error = nullptr);
bool ParseSceneText(const std::string& text, Scene* out,
                    std::string* error = nullptr);

// Token name -> ARGB (signed 32-bit in a long long, the designer
// colour convention).  Builtin light/dark defaults are merged
// under the library's declared tokens.
std::map<std::string, long long> ResolveTokens(const Scene& scene,
                                               bool dark);
// "#RGB" / "#RRGGBB" / "#RRGGBBAA" (model token form) -> ARGB.
bool ParseColor(const std::string& text, long long* argb);

struct GradientStop {
  double at = 0.0;      // 0..1
  long long argb = 0;   // token-resolved exact colour
};

struct DrawCmd {
  // Gradient/Shadow are the P1 fillGradient/shadowPath ops
  // (P1-REPORT §0); Fill/Stroke/Text keep their P0 meaning.
  enum class Kind { Fill, Stroke, Text, Gradient, Shadow };
  Kind kind = Kind::Fill;
  // Nested-instance / icon / group expansion prefixes the child
  // layer id: "<instance>/<layer>".
  std::string layer_id;
  std::vector<Point> points;  // polygon (output units, see below)
  bool closed = true;
  long long argb = 0;
  double stroke_width = 1.0;
  std::string text;  // Text
  Rect rect;         // Text bounds (output units)
  double font_size = 15.0;
  double letter_spacing = 0.0;   // Text (textStyles, P1)
  std::string overflow;          // Text: ellipsis/clip/wrap/shrink
  int max_lines = 0;             // Text, 0 = unset
  double gradient_angle = 0.0;   // Gradient: 0=left->right, 90=top->bottom
  std::vector<GradientStop> stops;  // Gradient
  double shadow_dx = 0.0;        // Shadow, scaled with size
  double shadow_dy = 0.0;
  double shadow_blur = 0.0;
};

struct EvalOptions {
  bool dark = false;
  std::string state = "normal";  // single state (P0 form)
  // Full state set (P1): merged in canonical order
  // normal<hover<focused<pressed<selected<disabled regardless
  // of list order.  When non-empty it supersedes `state`.
  std::vector<std::string> states;
  // Variant axis selections {axis: value}; unlisted axes use
  // their declared default.  Override order: base < variant <
  // state < instance override < animation.
  std::map<std::string, std::string> variants;
  double progress = 1.0;  // appear animation progress 0..1
  // Preview size in design units; 0 = designSize.  Layers with
  // constraints map by anchor/stretch rules, others scale
  // non-uniformly (P0口径).  Output commands are in this size's
  // coordinate space (design units when unset).
  double size_w = 0.0;
  double size_h = 0.0;
  // Property overrides by property id (e.g. {"text": "确定"}).
  // "*" applies to the single text layer when its bind is absent
  // from the map (layout-preview text propagation).
  std::map<std::string, std::string> text_overrides;
};

// Flatten one path layer to a polygon (anchors+handles cubic,
// roundRect parameter shape, or SVG-ish path string), before
// animation.  Empty for non-path layers.
std::vector<Point> LayerPolygon(const Json& layer);
// Arc-length resample of a closed polygon to `count` points.
std::vector<Point> ResampleClosed(const std::vector<Point>& poly,
                                  std::size_t count = 64);
double PolygonArea(const std::vector<Point>& poly);

// Evaluate the scene to normalized draw commands in design units.
std::vector<DrawCmd> Evaluate(const Scene& scene,
                              const EvalOptions& options);
// Hit areas at the evaluated progress/state (follow-shape areas
// test the current polygon; rect areas test their rect).
bool HitTest(const Scene& scene, const EvalOptions& options,
             double x, double y);

// ---------------------------------------------- preview sizing
// P0 residual (canvas node ~37x11dp vs design 160x72): a fresh
// node carries no declared 宽度/高度, the host measurer fell
// back to a generic metadata intrinsic (96x48) and the scene
// fit then subtracted 32dp padding and contain-fitted the
// design box, so the drawn box shrank to ~36x16.  The editor
// core口径: an undeclared/wrap (-2) node size IS the design
// size, and fitting a scene into its node rect uses the whole
// rect (padding only for the draw-mode canvas, passed in).
struct PreviewFit {
  double scale = 1.0;
  double ox = 0.0;  // offset of design box inside the rect
  double oy = 0.0;
  double w = 0.0;   // drawn design-box size
  double h = 0.0;
};
PreviewFit FitPreview(double rect_w, double rect_h, double design_w,
                      double design_h, double padding = 0.0);
// Node size for a drawn component: declared positive dp wins;
// absent/-2 (wrap) resolves to the design size, never to a
// generic intrinsic.  (-1 fill is the caller's offered size.)
std::pair<double, double> ResolveNodeSize(double declared_w,
                                          double declared_h,
                                          const Scene& scene);

// --------------------------------------- completeness (§8.6)
// Editor-side named report: code + component + location +
// severity ("error" blocks formal export, "warning" needs
// author confirmation).  Codes are the alignment table in
// P1-REPORT §3; checks the editor cannot judge are named in
// `not_checked` (tool-side / device-side), never silently
// counted as passed.
struct ValidationIssue {
  std::string code;
  std::string component;  // component id, "" = library level
  std::string location;   // layer/field locator
  std::string severity;   // "error" | "warning"
  std::string message;
};
struct ValidationReport {
  std::vector<ValidationIssue> issues;
  std::vector<std::string> not_checked;
  bool ok() const;  // no error-severity issue
  int errors() const;
  int warnings() const;
  bool HasCode(const std::string& code) const;
};
// Validate a whole library (library.json object + components
// by id).  `target_capabilities` empty = no target selected:
// item 11 is then reported in not_checked instead of judged.
ValidationReport ValidateLibrary(
    const Json& library,
    const std::map<std::string, Json>& components,
    const std::vector<std::string>& target_capabilities = {});

// ------------------------------------------------------------ editor
enum class Tool { Pen, RoundRect, Text, SlotHit, Seed };

struct LayerInfo {
  std::string id;
  std::string kind;  // path/text/...
  std::string label;
};

// Device-side default library location (host path口径: shared
// /sdcard/AsterIDE root).  Configurable per editor instance.
std::string DefaultLibraryDir();

struct DrawnEditor {
  std::string library_dir = DefaultLibraryDir();
  Json library;    // library.json object (Null when absent)
  Json component;  // current component object
  std::string component_id;
  std::string component_path;
  // Whole library in memory (P1): every listed component, so
  // switching, nested-instance preview and token edits follow
  // across components without re-reading disk.
  std::vector<std::string> component_ids;
  std::map<std::string, Json> components;
  bool loaded = false;
  bool dirty = false;
  bool library_dirty = false;  // token edits pending Save
  Tool tool = Tool::Pen;
  std::string selected_layer;
  double progress = 1.0;
  bool dark = false;
  bool pressed = false;  // P0 shorthand for state=="pressed"
  // Preview selection (P1): full state set, variant axes and
  // preview size (0 = designSize).
  std::string state = "normal";
  std::vector<std::string> states;
  std::map<std::string, std::string> variants;
  double preview_w = 0.0;
  double preview_h = 0.0;
  std::string message;
  bool message_error = false;

  void SetMessage(std::string text, bool is_error = false);
  // Load a neutral library directory (library.json +
  // components/<id>.json); all components load, first opens.
  bool LoadLibrary(const std::string& dir, std::string* error);
  // Switch the open component (unsaved edits are stashed in
  // `components`, so master/token changes follow everywhere).
  bool OpenComponent(const std::string& id, std::string* error);
  // Canonical save of the current component (atomic rename);
  // library.json is saved too when token edits dirtied it.
  bool Save(std::string* error);
  Scene CurrentScene() const;
  // Scene for any library component (token-follow checks).
  Scene SceneFor(const std::string& id) const;
  EvalOptions Options() const;
  // Edit a theme token ("light"/"dark"); every component
  // referencing it re-evaluates with the new colour.
  bool SetToken(const std::string& theme, const std::string& name,
                const std::string& hex, std::string* error);
  ValidationReport Validate(
      const std::vector<std::string>& target_capabilities = {})
      const;
  std::vector<LayerInfo> Layers() const;
  const Json* FindLayer(const std::string& id) const;
  Json* FindLayerMut(const std::string& id);
  std::string SelectedTextDefault() const;
  std::string KeyframesSummary() const;
  bool HitFollowsShape() const;

  // Tool operations (design units).  Each marks dirty on change.
  bool AddAnchor(double x, double y, std::string* error);
  bool AddRoundRect(double cx, double cy, std::string* error);
  bool SetSelectedTextDefault(const std::string& text,
                              std::string* error);
  bool ToggleHitFollow(std::string* error);
  bool SetSeed(double x, double y, std::string* error);
  void SetProgressStep(int step);  // 0..4 -> 0/25/50/75/100%
};

}  // namespace tiehuxer::designer::drawn
