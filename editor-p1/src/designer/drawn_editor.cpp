// Drawn-component editor core: see drawn_editor.h.
#include "drawn_editor.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <functional>
#include <sstream>

namespace tiehuxer::designer::drawn {
namespace {

double Round3(double v) { return std::round(v * 1000.0) / 1000.0; }

bool ReadFile(const std::string& path, std::string* out) {
  std::ifstream in(path, std::ios::binary);
  if (!in) return false;
  std::ostringstream buffer;
  buffer << in.rdbuf();
  *out = buffer.str();
  return true;
}

bool WriteFileAtomic(const std::string& path, const std::string& text,
                     std::string* error) {
  const std::filesystem::path target(path);
  const std::filesystem::path temp =
      target.parent_path() / ("." + target.filename().string() +
                              ".drawn-tmp");
  {
    std::ofstream out(temp, std::ios::binary | std::ios::trunc);
    if (!out) {
      *error = "无法写入临时文件：" + temp.string();
      return false;
    }
    out << text;
    out.flush();
    if (!out) {
      *error = "写入失败：" + path;
      return false;
    }
  }
  std::error_code ec;
  std::filesystem::rename(temp, target, ec);
  if (ec) {
    std::error_code ignored;
    std::filesystem::remove(temp, ignored);
    *error = "写入失败：" + path;
    return false;
  }
  return true;
}

void AppendUtf8(std::string* out, unsigned cp) {
  if (cp < 0x80) {
    *out += static_cast<char>(cp);
  } else if (cp < 0x800) {
    *out += static_cast<char>(0xC0 | (cp >> 6));
    *out += static_cast<char>(0x80 | (cp & 0x3F));
  } else if (cp < 0x10000) {
    *out += static_cast<char>(0xE0 | (cp >> 12));
    *out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
    *out += static_cast<char>(0x80 | (cp & 0x3F));
  } else {
    *out += static_cast<char>(0xF0 | (cp >> 18));
    *out += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
    *out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
    *out += static_cast<char>(0x80 | (cp & 0x3F));
  }
}

struct Parser {
  const std::string& s;
  std::size_t i = 0;
  std::string error;
  explicit Parser(const std::string& text) : s(text) {}
  void Ws() {
    while (i < s.size() &&
           (s[i] == ' ' || s[i] == '\t' || s[i] == '\n' ||
            s[i] == '\r'))
      ++i;
  }
  bool Fail(const char* what) {
    error = std::string(what) + " @" + std::to_string(i);
    return false;
  }
  bool Parse(Json* out) {
    Ws();
    if (!Value(out)) return false;
    Ws();
    return i >= s.size() || Fail("JSON 尾部多余内容");
  }
  bool Hex4(unsigned* cp) {
    if (i + 4 > s.size()) return Fail("JSON \\u 不完整");
    unsigned v = 0;
    for (int k = 0; k < 4; ++k) {
      const char h = s[i++];
      v <<= 4;
      if (h >= '0' && h <= '9') v += static_cast<unsigned>(h - '0');
      else if (h >= 'a' && h <= 'f') v += static_cast<unsigned>(h - 'a' + 10);
      else if (h >= 'A' && h <= 'F') v += static_cast<unsigned>(h - 'A' + 10);
      else return Fail("JSON \\u 非十六进制");
    }
    *cp = v;
    return true;
  }
  bool String(Json* out) {
    out->kind = Json::Kind::Str;
    ++i;
    while (i < s.size() && s[i] != '"') {
      if (s[i] == '\\' && i + 1 < s.size()) {
        const char e = s[++i];
        ++i;
        if (e == 'u') {
          unsigned cp = 0;
          if (!Hex4(&cp)) return false;
          if (cp >= 0xD800 && cp <= 0xDBFF && i + 1 < s.size() &&
              s[i] == '\\' && s[i + 1] == 'u') {
            i += 2;
            unsigned lo = 0;
            if (!Hex4(&lo)) return false;
            cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
          }
          AppendUtf8(&out->str, cp);
        } else {
          out->str += e == 'n' ? '\n' : e == 't' ? '\t'
                      : e == 'r' ? '\r' : e == 'b' ? '\b'
                      : e == 'f' ? '\f' : e;
        }
        continue;
      }
      out->str += s[i++];
    }
    if (i >= s.size()) return Fail("JSON 字符串未闭合");
    ++i;
    return true;
  }
  bool Value(Json* out) {
    Ws();
    if (i >= s.size()) return Fail("JSON 意外结束");
    const char c = s[i];
    if (c == '{') {
      out->kind = Json::Kind::Obj;
      ++i;
      Ws();
      if (i < s.size() && s[i] == '}') { ++i; return true; }
      while (true) {
        Json key;
        if (!Value(&key) || key.kind != Json::Kind::Str)
          return Fail("JSON 对象键须为字符串");
        Ws();
        if (i >= s.size() || s[i] != ':') return Fail("JSON 缺冒号");
        ++i;
        Json val;
        if (!Value(&val)) return false;
        out->obj.push_back({key.str, std::move(val)});
        Ws();
        if (i < s.size() && s[i] == ',') { ++i; continue; }
        if (i < s.size() && s[i] == '}') { ++i; return true; }
        return Fail("JSON 对象未闭合");
      }
    }
    if (c == '[') {
      out->kind = Json::Kind::Arr;
      ++i;
      Ws();
      if (i < s.size() && s[i] == ']') { ++i; return true; }
      while (true) {
        Json val;
        if (!Value(&val)) return false;
        out->arr.push_back(std::move(val));
        Ws();
        if (i < s.size() && s[i] == ',') { ++i; continue; }
        if (i < s.size() && s[i] == ']') { ++i; return true; }
        return Fail("JSON 数组未闭合");
      }
    }
    if (c == '"') return String(out);
    if (s.compare(i, 4, "true") == 0) {
      i += 4; out->kind = Json::Kind::Bool; out->boolean = true;
      return true;
    }
    if (s.compare(i, 5, "false") == 0) {
      i += 5; out->kind = Json::Kind::Bool; out->boolean = false;
      return true;
    }
    if (s.compare(i, 4, "null") == 0) {
      i += 4; out->kind = Json::Kind::Null;
      return true;
    }
    char* end = nullptr;
    const double v = std::strtod(s.c_str() + i, &end);
    if (end == s.c_str() + i) return Fail("JSON 值无法解析");
    const std::string token = s.substr(
        i, static_cast<std::size_t>(end - (s.c_str() + i)));
    i = static_cast<std::size_t>(end - s.c_str());
    out->kind = Json::Kind::Num;
    out->num = v;
    out->num_is_int =
        token.find_first_of(".eE") == std::string::npos;
    return true;
  }
};

std::string EscapeJson(const std::string& text) {
  std::string out = "\"";
  for (const char c : text) {
    switch (c) {
      case '"': out += "\\\""; break;
      case '\\': out += "\\\\"; break;
      case '\n': out += "\\n"; break;
      case '\r': out += "\\r"; break;
      case '\t': out += "\\t"; break;
      default:
        if (static_cast<unsigned char>(c) < 0x20) {
          char buf[8];
          std::snprintf(buf, sizeof(buf), "\\u%04x",
                        static_cast<unsigned char>(c));
          out += buf;
        } else {
          out += c;
        }
    }
  }
  out += '"';
  return out;
}

void WriteCanonical(const Json& v, int depth, std::string* out) {
  const std::string pad(static_cast<std::size_t>(depth) * 2, ' ');
  const std::string pad2(static_cast<std::size_t>(depth + 1) * 2,
                         ' ');
  switch (v.kind) {
    case Json::Kind::Null: *out += "null"; return;
    case Json::Kind::Bool:
      *out += v.boolean ? "true" : "false";
      return;
    case Json::Kind::Num: {
      if (v.num_is_int ||
          (v.num == std::floor(v.num) && std::fabs(v.num) < 9e15 &&
           std::fabs(v.num) >= 1.0)) {
        *out += std::to_string(
            static_cast<long long>(std::llround(v.num)));
      } else {
        char buf[64];
        std::snprintf(buf, sizeof(buf), "%.3f", Round3(v.num));
        *out += buf;
      }
      return;
    }
    case Json::Kind::Str: *out += EscapeJson(v.str); return;
    case Json::Kind::Arr: {
      if (v.arr.empty()) { *out += "[]"; return; }
      // Short numeric arrays (points/rects) stay on one line.
      bool numeric = v.arr.size() <= 4;
      for (const Json& e : v.arr)
        if (e.kind != Json::Kind::Num) numeric = false;
      if (numeric) {
        *out += "[";
        for (std::size_t k = 0; k < v.arr.size(); ++k) {
          if (k) *out += ", ";
          WriteCanonical(v.arr[k], depth, out);
        }
        *out += "]";
        return;
      }
      *out += "[\n";
      for (std::size_t k = 0; k < v.arr.size(); ++k) {
        *out += pad2;
        WriteCanonical(v.arr[k], depth + 1, out);
        if (k + 1 < v.arr.size()) *out += ",";
        *out += "\n";
      }
      *out += pad + "]";
      return;
    }
    case Json::Kind::Obj: {
      if (v.obj.empty()) { *out += "{}"; return; }
      std::vector<const std::pair<std::string, Json>*> entries;
      for (const auto& e : v.obj) entries.push_back(&e);
      std::stable_sort(entries.begin(), entries.end(),
                       [](const auto* a, const auto* b) {
                         return a->first < b->first;
                       });
      *out += "{\n";
      for (std::size_t k = 0; k < entries.size(); ++k) {
        *out += pad2 + EscapeJson(entries[k]->first) + ": ";
        WriteCanonical(entries[k]->second, depth + 1, out);
        if (k + 1 < entries.size()) *out += ",";
        *out += "\n";
      }
      *out += pad + "}";
      return;
    }
  }
}

bool PairOf(const Json* v, double* x, double* y) {
  if (!v) return false;
  if (v->IsArr() && v->arr.size() >= 2 &&
      v->arr[0].kind == Json::Kind::Num &&
      v->arr[1].kind == Json::Kind::Num) {
    *x = v->arr[0].num;
    *y = v->arr[1].num;
    return true;
  }
  if (v->IsObj() && v->Get("x") && v->Get("y")) {
    *x = v->Num("x");
    *y = v->Num("y");
    return true;
  }
  return false;
}

bool RectOf(const Json* v, Rect* rect) {
  if (!v) return false;
  if (v->IsArr() && v->arr.size() >= 4) {
    for (int k = 0; k < 4; ++k)
      if (v->arr[static_cast<std::size_t>(k)].kind != Json::Kind::Num)
        return false;
    rect->x = v->arr[0].num;
    rect->y = v->arr[1].num;
    rect->w = v->arr[2].num;
    rect->h = v->arr[3].num;
    return true;
  }
  if (v->IsObj()) {
    rect->x = v->Num("x");
    rect->y = v->Num("y");
    rect->w = v->Num("width", v->Num("w"));
    rect->h = v->Num("height", v->Num("h"));
    return rect->w > 0 && rect->h > 0;
  }
  return false;
}

Point Cubic(Point p0, Point p1, Point p2, Point p3, double t) {
  const double u = 1.0 - t;
  const double a = u * u * u, b = 3 * u * u * t, c = 3 * u * t * t,
               d = t * t * t;
  return {a * p0.x + b * p1.x + c * p2.x + d * p3.x,
          a * p0.y + b * p1.y + c * p2.y + d * p3.y};
}

void FlattenCubic(std::vector<Point>* out, Point p0, Point p1,
                  Point p2, Point p3) {
  constexpr int kSteps = 16;
  for (int k = 1; k <= kSteps; ++k)
    out->push_back(Cubic(p0, p1, p2, p3,
                         static_cast<double>(k) / kSteps));
}

// Minimal SVG-ish path: M/L/H/V/C/Q/Z absolute commands.
std::vector<Point> FlattenSvgPath(const std::string& d) {
  std::vector<Point> out;
  std::size_t i = 0;
  Point cur{0, 0}, start{0, 0};
  auto skip = [&] {
    while (i < d.size() &&
           (d[i] == ' ' || d[i] == ',' || d[i] == '\n' ||
            d[i] == '\t'))
      ++i;
  };
  auto number = [&](double* v) {
    skip();
    char* end = nullptr;
    *v = std::strtod(d.c_str() + i, &end);
    if (end == d.c_str() + i) return false;
    i = static_cast<std::size_t>(end - d.c_str());
    return true;
  };
  while (true) {
    skip();
    if (i >= d.size()) break;
    const char cmd = d[i++];
    double a = 0, b = 0, c = 0, e = 0, f = 0, g = 0;
    if (cmd == 'M' || cmd == 'L') {
      if (!number(&a) || !number(&b)) break;
      cur = {a, b};
      if (cmd == 'M') start = cur;
      out.push_back(cur);
    } else if (cmd == 'H') {
      if (!number(&a)) break;
      cur.x = a;
      out.push_back(cur);
    } else if (cmd == 'V') {
      if (!number(&a)) break;
      cur.y = a;
      out.push_back(cur);
    } else if (cmd == 'C') {
      if (!number(&a) || !number(&b) || !number(&c) ||
          !number(&e) || !number(&f) || !number(&g))
        break;
      FlattenCubic(&out, cur, {a, b}, {c, e}, {f, g});
      cur = {f, g};
    } else if (cmd == 'Q') {
      if (!number(&a) || !number(&b) || !number(&c) ||
          !number(&e))
        break;
      const Point ctrl{a, b}, end{c, e};
      FlattenCubic(&out, cur,
                   {cur.x + 2.0 / 3 * (ctrl.x - cur.x),
                    cur.y + 2.0 / 3 * (ctrl.y - cur.y)},
                   {end.x + 2.0 / 3 * (ctrl.x - end.x),
                    end.y + 2.0 / 3 * (ctrl.y - end.y)},
                   end);
      cur = end;
    } else if (cmd == 'Z' || cmd == 'z') {
      cur = start;
    } else {
      break;
    }
  }
  return out;
}

std::vector<Point> RoundRectPolygon(Rect r, double radius) {
  const double rad =
      std::max(0.0, std::min(radius, std::min(r.w, r.h) / 2.0));
  std::vector<Point> out;
  const Point centers[4] = {
      {r.x + r.w - rad, r.y + rad},
      {r.x + r.w - rad, r.y + r.h - rad},
      {r.x + rad, r.y + r.h - rad},
      {r.x + rad, r.y + rad}};
  const double starts[4] = {-1.5707963, 0.0, 1.5707963, 3.1415927};
  for (int corner = 0; corner < 4; ++corner) {
    constexpr int kSteps = 8;
    for (int k = 0; k <= kSteps; ++k) {
      const double angle =
          starts[corner] +
          1.5707963 * static_cast<double>(k) / kSteps;
      out.push_back({centers[corner].x + rad * std::cos(angle),
                     centers[corner].y + rad * std::sin(angle)});
    }
  }
  return out;
}

long long WithAlpha(long long argb, double alpha) {
  const double a = std::clamp(alpha, 0.0, 1.0);
  const auto u = static_cast<std::uint32_t>(argb);
  const auto scaled = static_cast<std::uint32_t>(
      std::llround(static_cast<double>((u >> 24) & 0xFF) * a));
  return static_cast<long long>(
      static_cast<std::int32_t>((scaled << 24) | (u & 0x00FFFFFF)));
}

// Colour reference: {token:"primary"} / {color:"#.."} / "#.." /
// ARGB number.  Returns false when absent/unresolvable.
bool ResolvePaint(const Json* paint,
                  const std::map<std::string, long long>& tokens,
                  long long* argb) {
  if (!paint) return false;
  if (paint->kind == Json::Kind::Num) {
    *argb = static_cast<long long>(paint->num);
    return true;
  }
  if (paint->kind == Json::Kind::Str)
    return ParseColor(paint->str, argb);
  if (paint->IsObj()) {
    const std::string token = paint->Text("token");
    if (!token.empty()) {
      const auto it = tokens.find(token);
      if (it != tokens.end()) {
        *argb = it->second;
        return true;
      }
      return false;
    }
    if (const Json* color = paint->Get("color"))
      return ResolvePaint(color, tokens, argb);
  }
  return false;
}

void MergeTokenTable(
    const Json* table,
    std::map<std::string, long long>* tokens) {
  if (!table || !table->IsObj()) return;
  for (const auto& [name, value] : table->obj) {
    long long argb = 0;
    if (value.kind == Json::Kind::Str &&
        ParseColor(value.str, &argb))
      (*tokens)[name] = argb;
    else if (value.kind == Json::Kind::Num)
      (*tokens)[name] = static_cast<long long>(value.num);
  }
}

const Json* LayersOf(const Json& component) {
  const Json* layers = component.Get("layers");
  return layers && layers->IsArr() ? layers : nullptr;
}

}  // namespace

// ------------------------------------------------------------ Json API
Json Json::BoolOf(bool v) {
  Json j; j.kind = Kind::Bool; j.boolean = v; return j;
}
Json Json::IntOf(long long v) {
  Json j; j.kind = Kind::Num; j.num = static_cast<double>(v);
  j.num_is_int = true; return j;
}
Json Json::NumOf(double v) {
  Json j; j.kind = Kind::Num; j.num = v;
  j.num_is_int = v == std::floor(v) && std::fabs(v) < 9e15;
  return j;
}
Json Json::StrOf(std::string v) {
  Json j; j.kind = Kind::Str; j.str = std::move(v); return j;
}
Json Json::ArrOf(std::vector<Json> v) {
  Json j; j.kind = Kind::Arr; j.arr = std::move(v); return j;
}
Json Json::ObjOf(std::vector<std::pair<std::string, Json>> v) {
  Json j; j.kind = Kind::Obj; j.obj = std::move(v); return j;
}
const Json* Json::Get(const char* key) const {
  if (kind != Kind::Obj) return nullptr;
  for (const auto& [k, v] : obj)
    if (k == key) return &v;
  return nullptr;
}
Json* Json::GetMut(const char* key) {
  if (kind != Kind::Obj) return nullptr;
  for (auto& [k, v] : obj)
    if (k == key) return &v;
  return nullptr;
}
void Json::Set(const std::string& key, Json value) {
  if (kind != Kind::Obj) {
    kind = Kind::Obj;
    obj.clear();
  }
  for (auto& [k, v] : obj)
    if (k == key) {
      v = std::move(value);
      return;
    }
  obj.push_back({key, std::move(value)});
}
std::string Json::Text(const char* key,
                       const std::string& fallback) const {
  const Json* v = Get(key);
  return v && v->kind == Kind::Str ? v->str : fallback;
}
double Json::Num(const char* key, double fallback) const {
  const Json* v = Get(key);
  return v && v->kind == Kind::Num ? v->num : fallback;
}
bool Json::BoolOr(const char* key, bool fallback) const {
  const Json* v = Get(key);
  return v && v->kind == Kind::Bool ? v->boolean : fallback;
}

bool ParseJson(const std::string& text, Json* out,
               std::string* error) {
  Parser parser(text);
  if (!parser.Parse(out)) {
    if (error) *error = parser.error;
    return false;
  }
  return true;
}

std::string CanonicalJson(const Json& value) {
  std::string out;
  WriteCanonical(value, 0, &out);
  out += "\n";
  return out;
}

bool ParseColor(const std::string& text, long long* argb) {
  if (text.empty() || text[0] != '#') return false;
  const std::string hex = text.substr(1);
  auto digit = [](char c) -> int {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
  };
  std::vector<unsigned> bytes;
  if (hex.size() == 3) {
    for (const char c : hex) {
      const int d = digit(c);
      if (d < 0) return false;
      bytes.push_back(static_cast<unsigned>(d * 17));
    }
    bytes.push_back(0xFF);
  } else if (hex.size() == 6 || hex.size() == 8) {
    for (std::size_t k = 0; k < hex.size(); k += 2) {
      const int hi = digit(hex[k]), lo = digit(hex[k + 1]);
      if (hi < 0 || lo < 0) return false;
      bytes.push_back(static_cast<unsigned>(hi * 16 + lo));
    }
    if (hex.size() == 6) bytes.push_back(0xFF);
  } else {
    return false;
  }
  // Model token form is #RRGGBBAA (alpha last).
  const std::uint32_t packed = (bytes[3] << 24) | (bytes[0] << 16) |
                               (bytes[1] << 8) | bytes[2];
  *argb = static_cast<long long>(static_cast<std::int32_t>(packed));
  return true;
}

// ------------------------------------------------------------ scene
bool ParseScene(const Json& root, Scene* out, std::string* error) {
  Scene scene;
  if (const Json* comp = root.Get("component");
      comp && comp->IsObj()) {
    scene.component = *comp;
    scene.envelope = root;
  } else if (root.IsObj() && root.Get("layers")) {
    scene.component = root;
    scene.envelope = root;
  } else {
    if (error) *error = "场景数据缺少 component/layers";
    return false;
  }
  scene.id = scene.component.Text("id");
  double w = 0, h = 0;
  if (PairOf(scene.component.Get("designSize"), &w, &h)) {
    scene.design_w = w;
    scene.design_h = h;
  } else if (const Json* size = scene.component.Get("designSize");
             size && size->IsObj()) {
    scene.design_w = size->Num("width", size->Num("w"));
    scene.design_h = size->Num("height", size->Num("h"));
  }
  // drawlib-preview/1 form (adapter 绘制预览）: pre-resampled
  // layer points + appear{keyframes} instead of animations[].
  if (!scene.component.Get("animations")) {
    if (const Json* appear = scene.component.Get("appear");
        appear && appear->IsObj() && appear->Get("keyframes")) {
      Json anim = Json::ObjOf({
          {"id", Json::StrOf("appear")},
          {"keyframes", *appear->Get("keyframes")},
          {"trigger", Json::StrOf("appear")},
      });
      scene.component.Set("animations",
                          Json::ArrOf({std::move(anim)}));
    }
  }
  if (scene.design_w <= 0 || scene.design_h <= 0) {
    scene.design_w = 160;
    scene.design_h = 64;
  }
  // Sibling components for nested-instance expansion (P1):
  // envelope "components" as id->component map or component
  // array; the open component always wins its own id.
  if (const Json* comps = scene.envelope.Get("components")) {
    if (comps->IsObj()) {
      for (const auto& [id, comp] : comps->obj)
        if (comp.IsObj()) scene.components[id] = comp;
    } else if (comps->IsArr())
      for (const Json& comp : comps->arr)
        if (comp.IsObj() && !comp.Text("id").empty())
          scene.components[comp.Text("id")] = comp;
  }
  if (!scene.id.empty()) scene.components[scene.id] = scene.component;
  scene.valid = true;
  *out = std::move(scene);
  return true;
}

bool ParseSceneText(const std::string& text, Scene* out,
                    std::string* error) {
  Json root;
  if (!ParseJson(text, &root, error)) return false;
  return ParseScene(root, out, error);
}

std::map<std::string, long long> ResolveTokens(const Scene& scene,
                                               bool dark) {
  std::map<std::string, long long> tokens;
  auto put = [&](const char* name, const char* hex) {
    long long argb = 0;
    if (ParseColor(hex, &argb)) tokens[name] = argb;
  };
  if (dark) {
    put("primary", "#7AA5F5");
    put("primaryPressed", "#5B8DEF");
    put("primaryDisabled", "#44557A");
    put("onPrimary", "#0B1526");
    put("surface", "#141A24");
    put("outline", "#A9C2F7");
    put("text", "#FFFFFF");
  } else {
    put("primary", "#2F6FED");
    put("primaryPressed", "#1D4FB8");
    put("primaryDisabled", "#9DB8E8");
    put("onPrimary", "#FFFFFF");
    put("surface", "#F5F7FA");
    put("outline", "#1D4FB8");
    put("text", "#212121");
  }
  const Json& env = scene.envelope;
  const char* theme = dark ? "dark" : "light";
  if (const Json* tokens_obj = env.Get("tokens")) {
    if (const Json* themed = tokens_obj->Get(theme))
      MergeTokenTable(themed, &tokens);
    else
      MergeTokenTable(tokens_obj, &tokens);  // flat = both themes
  }
  if (const Json* themes = env.Get("themes"))
    if (const Json* themed = themes->Get(theme)) {
      MergeTokenTable(themed->Get("tokens"), &tokens);
      MergeTokenTable(themed, &tokens);
    }
  if (const Json* comp_tokens = scene.component.Get("tokens"))
    if (const Json* themed = comp_tokens->Get(theme))
      MergeTokenTable(themed, &tokens);
  return tokens;
}

std::vector<Point> LayerPolygon(const Json& layer) {
  const Json* shape = layer.Get("shape");
  const std::string type =
      shape ? shape->Text("type") : layer.Text("kind");
  if (type == "roundRect" || type == "roundedRect") {
    Rect rect;
    if (!RectOf(shape ? shape->Get("rect") : layer.Get("rect"),
                &rect))
      return {};
    const double radius =
        shape ? shape->Num("radius", shape->Num("cornerRadius", 12))
              : layer.Num("radius", 12);
    return RoundRectPolygon(rect, radius);
  }
  const Json* anchors =
      shape ? shape->Get("anchors") : layer.Get("anchors");
  if (!anchors && shape) anchors = shape->Get("points");
  if (!anchors) anchors = layer.Get("points");
  if (anchors && anchors->IsArr() && !anchors->arr.empty()) {
    std::vector<Point> pts;
    for (const Json& a : anchors->arr) {
      double x = 0, y = 0;
      if (PairOf(&a, &x, &y)) pts.push_back({x, y});
    }
    if (pts.size() < 2) return pts;
    const Json* handles =
        shape ? shape->Get("handles") : layer.Get("handles");
    const bool closed =
        shape ? shape->BoolOr("closed", true)
              : layer.BoolOr("closed", true);
    std::vector<Point> out;
    const std::size_t n = pts.size();
    const std::size_t segments = closed ? n : n - 1;
    out.push_back(pts[0]);
    for (std::size_t k = 0; k < segments; ++k) {
      const Point p0 = pts[k];
      const Point p3 = pts[(k + 1) % n];
      Point p1 = p0, p2 = p3;
      bool curved = false;
      if (handles && handles->IsArr() && handles->arr.size() == n) {
        double hx = 0, hy = 0;
        const Json& h0 = handles->arr[k];
        const Json& h1 = handles->arr[(k + 1) % n];
        if (h0.IsArr() && h0.arr.size() >= 2 &&
            PairOf(&h0.arr[1], &hx, &hy)) {
          p1 = {hx, hy};
          curved = true;
        }
        if (h1.IsArr() && h1.arr.size() >= 1 &&
            PairOf(&h1.arr[0], &hx, &hy)) {
          p2 = {hx, hy};
          curved = true;
        }
      }
      if (curved)
        FlattenCubic(&out, p0, p1, p2, p3);
      else
        out.push_back(p3);
    }
    return out;
  }
  const std::string path_text =
      shape ? shape->Text("path") : layer.Text("path");
  if (!path_text.empty()) return FlattenSvgPath(path_text);
  return {};
}

std::vector<Point> ResampleClosed(const std::vector<Point>& poly,
                                  std::size_t count) {
  if (poly.empty() || count == 0) return {};
  std::vector<Point> pts = poly;
  if (pts.size() > 1 &&
      std::hypot(pts.front().x - pts.back().x,
                 pts.front().y - pts.back().y) < 1e-9)
    pts.pop_back();
  if (pts.size() == 1)
    return std::vector<Point>(count, pts[0]);
  std::vector<double> lengths(pts.size());
  double total = 0;
  for (std::size_t k = 0; k < pts.size(); ++k) {
    const Point a = pts[k];
    const Point b = pts[(k + 1) % pts.size()];
    lengths[k] = std::hypot(b.x - a.x, b.y - a.y);
    total += lengths[k];
  }
  if (total < 1e-9) return std::vector<Point>(count, pts[0]);
  std::vector<Point> out;
  out.reserve(count);
  std::size_t seg = 0;
  double seg_start = 0;
  for (std::size_t k = 0; k < count; ++k) {
    const double target =
        total * static_cast<double>(k) / static_cast<double>(count);
    while (seg + 1 < pts.size() &&
           seg_start + lengths[seg] < target) {
      seg_start += lengths[seg];
      ++seg;
    }
    const Point a = pts[seg];
    const Point b = pts[(seg + 1) % pts.size()];
    const double t = lengths[seg] < 1e-9
                         ? 0
                         : (target - seg_start) / lengths[seg];
    out.push_back({a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t});
  }
  return out;
}

double PolygonArea(const std::vector<Point>& poly) {
  double sum = 0;
  for (std::size_t k = 0; k < poly.size(); ++k) {
    const Point a = poly[k];
    const Point b = poly[(k + 1) % poly.size()];
    sum += a.x * b.y - b.x * a.y;
  }
  return std::fabs(sum) / 2.0;
}

namespace {

// Per-layer keyframe override at `progress` from the appear
// animation: seed point / rest flag / opacity, interpolated.
struct KeyframeState {
  bool has_shape = false;
  bool seed = false;
  Point seed_point;
  double opacity = -1;  // -1 = untouched
};

KeyframeState KeyframeAt(const Json& component,
                         const std::string& layer_id,
                         double progress) {
  KeyframeState result;
  const Json* animations = component.Get("animations");
  if (!animations || !animations->IsArr() || animations->arr.empty())
    return result;
  const Json* chosen = nullptr;
  for (const Json& anim : animations->arr) {
    const std::string target =
        anim.Text("layer", anim.Text("target"));
    if (target.empty() || target == layer_id) {
      chosen = &anim;
      if (anim.Text("id") == "appear" ||
          anim.Text("trigger") == "appear")
        break;
    }
  }
  if (!chosen) return result;
  const Json* keyframes = chosen->Get("keyframes");
  if (!keyframes || !keyframes->IsArr() || keyframes->arr.empty())
    return result;
  struct Frame {
    double at;
    const Json* layer;  // per-layer override or nullptr
  };
  std::vector<Frame> frames;
  for (const Json& kf : keyframes->arr) {
    const Json* layer = nullptr;
    if (const Json* layers = kf.Get("layers"))
      layer = layers->Get(layer_id.c_str());
    if (!layer && (kf.Get("seed") || kf.Get("shape") ||
                   kf.Get("rest")))
      layer = &kf;
    frames.push_back({kf.Num("at", 0), layer});
  }
  std::stable_sort(frames.begin(), frames.end(),
                   [](const Frame& a, const Frame& b) {
                     return a.at < b.at;
                   });
  auto read = [](const Json* layer, KeyframeState* state) {
    if (!layer) return;
    const Json* shape = layer->Get("shape");
    const Json* seed = layer->Get("seed");
    if (!seed && shape) seed = shape->Get("seed");
    double x = 0, y = 0;
    if (PairOf(seed, &x, &y)) {
      state->has_shape = true;
      state->seed = true;
      state->seed_point = {x, y};
    } else if (layer->BoolOr("rest") ||
               (shape && shape->BoolOr("rest"))) {
      state->has_shape = true;
      state->seed = false;
    }
    if (const Json* opacity = layer->Get("opacity");
        opacity && opacity->kind == Json::Kind::Num)
      state->opacity = opacity->num;
  };
  if (progress <= frames.front().at) {
    read(frames.front().layer, &result);
    return result;
  }
  if (progress >= frames.back().at) {
    read(frames.back().layer, &result);
    return result;
  }
  for (std::size_t k = 0; k + 1 < frames.size(); ++k) {
    if (progress < frames[k].at || progress > frames[k + 1].at)
      continue;
    KeyframeState a, b;
    read(frames[k].layer, &a);
    read(frames[k + 1].layer, &b);
    const double span = frames[k + 1].at - frames[k].at;
    const double t =
        span < 1e-9 ? 1.0 : (progress - frames[k].at) / span;
    // Shape interpolation itself happens on resampled points in
    // Evaluate; here report the segment via a synthetic state:
    // seed weight is carried in seed_point interpolation done by
    // the caller through ShapePointsAt.  Opacity lerps here.
    result = a;
    result.has_shape = a.has_shape || b.has_shape;
    if (a.opacity >= 0 && b.opacity >= 0)
      result.opacity = a.opacity + (b.opacity - a.opacity) * t;
    else if (b.opacity >= 0)
      result.opacity = b.opacity;
    return result;
  }
  return result;
}

// Resampled shape points at progress: rest points lerped toward
// the seed point by the keyframe segment weight.
std::vector<Point> ShapePointsAt(const Json& component,
                                 const Json& layer,
                                 double progress) {
  const std::vector<Point> rest =
      ResampleClosed(LayerPolygon(layer), 64);
  if (rest.empty() || progress >= 1.0) return rest;
  const std::string layer_id = layer.Text("id");
  const Json* animations = component.Get("animations");
  if (!animations || !animations->IsArr()) return rest;
  for (const Json& anim : animations->arr) {
    const Json* keyframes = anim.Get("keyframes");
    if (!keyframes || !keyframes->IsArr()) continue;
    struct Frame {
      double at;
      bool has_seed;
      Point seed;
      bool rest;
    };
    std::vector<Frame> frames;
    for (const Json& kf : keyframes->arr) {
      const Json* entry = nullptr;
      if (const Json* layers = kf.Get("layers"))
        entry = layers->Get(layer_id.c_str());
      if (!entry) entry = &kf;
      const Json* shape = entry->Get("shape");
      const Json* seed = entry->Get("seed");
      if (!seed && shape) seed = shape->Get("seed");
      double x = 0, y = 0;
      Frame frame{kf.Num("at", 0), PairOf(seed, &x, &y), {x, y},
                  entry->BoolOr("rest") ||
                      (shape && shape->BoolOr("rest"))};
      if (frame.has_seed || frame.rest) frames.push_back(frame);
    }
    if (frames.empty()) continue;
    std::stable_sort(frames.begin(), frames.end(),
                     [](const Frame& a, const Frame& b) {
                       return a.at < b.at;
                     });
    auto points_of = [&](const Frame& frame) {
      return frame.has_seed
                 ? std::vector<Point>(64, frame.seed)
                 : rest;
    };
    if (progress <= frames.front().at)
      return points_of(frames.front());
    if (progress >= frames.back().at)
      return points_of(frames.back());
    for (std::size_t k = 0; k + 1 < frames.size(); ++k) {
      if (progress < frames[k].at || progress > frames[k + 1].at)
        continue;
      const double span = frames[k + 1].at - frames[k].at;
      const double t =
          span < 1e-9 ? 1.0 : (progress - frames[k].at) / span;
      const std::vector<Point> a = points_of(frames[k]);
      const std::vector<Point> b = points_of(frames[k + 1]);
      std::vector<Point> out(64);
      for (std::size_t j = 0; j < 64; ++j)
        out[j] = {a[j].x + (b[j].x - a[j].x) * t,
                  a[j].y + (b[j].y - a[j].y) * t};
      return out;
    }
    return rest;
  }
  return rest;
}

const Json* StateOverride(const Json& component,
                          const std::string& state,
                          const std::string& layer_id) {
  if (state.empty() || state == "normal") return nullptr;
  const Json* overrides = component.Get("stateOverrides");
  if (!overrides) return nullptr;
  const Json* by_state = overrides->Get(state.c_str());
  if (!by_state) return nullptr;
  if (const Json* layers = by_state->Get("layers"))
    return layers->Get(layer_id.c_str());
  return by_state->Get(layer_id.c_str());
}

std::string PropertyDefault(const Json& component,
                            const std::string& id) {
  const Json* props = component.Get("properties");
  if (!props || !props->IsArr()) return "";
  for (const Json& prop : props->arr)
    if (prop.Text("id") == id)
      return prop.Text("default");
  return "";
}

double TextFontSize(const Scene& scene, const Json& layer) {
  if (const Json* size = layer.Get("fontSize");
      size && size->kind == Json::Kind::Num)
    return size->num;
  const std::string style = layer.Text("style");
  if (!style.empty()) {
    if (const Json* styles = scene.envelope.Get("textStyles"))
      if (const Json* entry = styles->Get(style.c_str()))
        return entry->Num("fontSize", 15);
    if (const Json* styles = scene.component.Get("textStyles"))
      if (const Json* entry = styles->Get(style.c_str()))
        return entry->Num("fontSize", 15);
  }
  return 15;
}

}  // namespace

// -------------------------------------------------- P1 evaluation
// Recursive evaluator: base < variant < state < instance
// override < animation.  A Frame maps one component's design
// coordinates to output coordinates (preview size at the root,
// instance rect for nested components); per-layer constraints
// (anchor/stretch) refine the mapping when target != design.
namespace {

struct Frame {
  double dw = 1, dh = 1;  // design size
  double tw = 1, th = 1;  // target size
  double ox = 0, oy = 0;  // target origin
};

double MapAxis(double v, double design, double target,
               const Json* constraints, bool x_axis) {
  const double delta = target - design;
  if (constraints && constraints->IsObj()) {
    const Json* stretch =
        constraints->Get(x_axis ? "stretchX" : "stretchY");
    double a = 0, b = 0;
    if (PairOf(stretch, &a, &b) && b > a) {
      if (v <= a) return v;
      if (v >= b) return v + delta;
      return a + (v - a) * ((b - a) + delta) / (b - a);
    }
    if (const Json* anchor = constraints->Get("anchor");
        anchor && anchor->IsObj()) {
      const bool lo = anchor->BoolOr(x_axis ? "left" : "top");
      const bool hi = anchor->BoolOr(x_axis ? "right" : "bottom");
      if (lo && hi) return design > 0 ? v * target / design : v;
      if (lo) return v;
      if (hi) return v + delta;
      return v + delta / 2.0;  // unanchored: centre-follow
    }
  }
  return design > 0 ? v * target / design : v;
}

Point MapPoint(const Frame& f, const Json* constraints, Point p) {
  return {f.ox + MapAxis(p.x, f.dw, f.tw, constraints, true),
          f.oy + MapAxis(p.y, f.dh, f.th, constraints, false)};
}

Rect MapRect(const Frame& f, const Json* constraints, Rect r) {
  const Point a = MapPoint(f, constraints, {r.x, r.y});
  const Point b = MapPoint(f, constraints, {r.x + r.w, r.y + r.h});
  return {a.x, a.y, b.x - a.x, b.y - a.y};
}

std::vector<Point> MapPoints(const Frame& f,
                             const Json* constraints,
                             const std::vector<Point>& pts) {
  std::vector<Point> out;
  out.reserve(pts.size());
  for (const Point& p : pts) out.push_back(MapPoint(f, constraints, p));
  return out;
}

std::vector<Point> RectPolygon(Rect r) {
  return {{r.x, r.y}, {r.x + r.w, r.y}, {r.x + r.w, r.y + r.h},
          {r.x, r.y + r.h}};
}

const char* kStateOrder[] = {"normal",   "hover",    "focused",
                             "pressed",  "selected", "disabled"};

std::vector<std::string> CanonicalStates(
    const EvalOptions& options) {
  std::vector<std::string> wanted = options.states;
  if (wanted.empty() && !options.state.empty())
    wanted.push_back(options.state);
  std::vector<std::string> out;
  for (const char* name : kStateOrder)
    if (std::find(wanted.begin(), wanted.end(), name) !=
        wanted.end())
      out.push_back(name);
  for (const std::string& name : wanted)  // unknown states last
    if (std::find(out.begin(), out.end(), name) == out.end())
      out.push_back(name);
  return out;
}

void MergeOverride(Json* layer, const Json* override) {
  if (!override || !override->IsObj()) return;
  for (const auto& [key, value] : override->obj) {
    if (key == "layers") continue;  // wrapper form, not a field
    layer->Set(key, value);
  }
}

Json EffectiveLayer(const Json& component, const Json& layer,
                    const std::map<std::string, std::string>& variants,
                    const std::vector<std::string>& states,
                    const Json* instance_override) {
  Json eff = layer;
  const std::string id = layer.Text("id");
  // Variant axes: declared default when unselected.
  std::map<std::string, std::string> selected = variants;
  if (const Json* axes = component.Get("variantAxes");
      axes && axes->IsArr())
    for (const Json& axis : axes->arr) {
      const std::string axis_id = axis.Text("id");
      if (!axis_id.empty() && !selected.count(axis_id) &&
          !axis.Text("default").empty())
        selected[axis_id] = axis.Text("default");
    }
  if (const Json* by_axis = component.Get("variantOverrides");
      by_axis && by_axis->IsObj())
    for (const auto& [axis_id, value] : selected)
      if (const Json* by_value = by_axis->Get(axis_id.c_str()))
        if (const Json* by_layer = by_value->Get(value.c_str()))
          MergeOverride(&eff, by_layer->Get(id.c_str()));
  for (const std::string& state : states)
    MergeOverride(&eff, StateOverride(component, state, id));
  MergeOverride(&eff, instance_override);
  return eff;
}

struct EvalCtx {
  const Scene& scene;
  std::map<std::string, long long> tokens;
  double progress = 1.0;
};

void EmitShadow(const EvalCtx& ctx, const Json& eff,
                const std::vector<Point>& points, const Frame& f,
                const std::string& id, double opacity,
                std::vector<DrawCmd>* cmds) {
  const Json* shadow = eff.Get("shadow");
  if (!shadow || !shadow->IsObj() || points.empty()) return;
  long long argb = 0;
  if (!ResolvePaint(shadow, ctx.tokens, &argb)) {
    const auto it = ctx.tokens.find("outline");
    argb = it != ctx.tokens.end() ? it->second : 0;
  }
  const double sx = f.dw > 0 ? f.tw / f.dw : 1.0;
  const double sy = f.dh > 0 ? f.th / f.dh : 1.0;
  DrawCmd cmd;
  cmd.kind = DrawCmd::Kind::Shadow;
  cmd.layer_id = id;
  cmd.points = points;
  cmd.argb = WithAlpha(argb, opacity * shadow->Num("opacity", 1.0));
  cmd.shadow_dx = shadow->Num("dx") * sx;
  cmd.shadow_dy = shadow->Num("dy") * sy;
  cmd.shadow_blur = shadow->Num("blur") * (sx + sy) / 2.0;
  cmds->push_back(std::move(cmd));
}

// Fill paint: gradient object -> Gradient cmd, else solid Fill.
void EmitFill(const EvalCtx& ctx, const Json* fill,
              const std::vector<Point>& points,
              const std::string& id, double opacity,
              std::vector<DrawCmd>* cmds) {
  if (!fill || points.empty()) return;
  if (fill->IsObj()) {
    if (const Json* gradient = fill->Get("gradient");
        gradient && gradient->IsObj()) {
      DrawCmd cmd;
      cmd.kind = DrawCmd::Kind::Gradient;
      cmd.layer_id = id;
      cmd.points = points;
      cmd.gradient_angle = gradient->Num("angle");
      if (const Json* stops = gradient->Get("stops");
          stops && stops->IsArr())
        for (const Json& stop : stops->arr) {
          long long argb = 0;
          if (ResolvePaint(&stop, ctx.tokens, &argb))
            cmd.stops.push_back(
                {stop.Num("at"), WithAlpha(argb, opacity)});
        }
      if (!cmd.stops.empty()) {
        cmd.argb = cmd.stops.front().argb;
        cmds->push_back(std::move(cmd));
        return;
      }
    }
  }
  long long argb = 0;
  if (!ResolvePaint(fill, ctx.tokens, &argb)) return;
  DrawCmd cmd;
  cmd.kind = DrawCmd::Kind::Fill;
  cmd.layer_id = id;
  cmd.points = points;
  cmd.argb = WithAlpha(argb, opacity);
  cmds->push_back(std::move(cmd));
}

void EmitStroke(const EvalCtx& ctx, const Json* stroke,
                const std::vector<Point>& points, const Frame& f,
                const std::string& id, double opacity,
                std::vector<DrawCmd>* cmds) {
  if (!stroke || points.empty()) return;
  long long argb = 0;
  if (!ResolvePaint(stroke, ctx.tokens, &argb)) return;
  const double sx = f.dw > 0 ? f.tw / f.dw : 1.0;
  const double sy = f.dh > 0 ? f.th / f.dh : 1.0;
  DrawCmd cmd;
  cmd.kind = DrawCmd::Kind::Stroke;
  cmd.layer_id = id;
  cmd.points = points;
  cmd.argb = WithAlpha(argb, opacity);
  cmd.stroke_width = (stroke->IsObj() ? stroke->Num("width", 1.0)
                                      : 1.0) *
                     (sx + sy) / 2.0;
  cmds->push_back(std::move(cmd));
}

const Json* TextStyleOf(const Scene& scene, const Json& component,
                        const Json& layer) {
  const std::string style = layer.Text("style");
  if (style.empty()) return nullptr;
  if (const Json* styles = scene.envelope.Get("textStyles"))
    if (const Json* entry = styles->Get(style.c_str())) return entry;
  if (const Json* styles = component.Get("textStyles"))
    if (const Json* entry = styles->Get(style.c_str())) return entry;
  return nullptr;
}

double EstimateTextWidth(const std::string& text, double font) {
  double w = 0;
  for (std::size_t i = 0; i < text.size();) {
    const unsigned char c = static_cast<unsigned char>(text[i]);
    if (c < 0x80) { w += font * 0.58; i += 1; }
    else if (c >= 0xF0) { w += font; i += 4; }
    else if (c >= 0xE0) { w += font; i += 3; }
    else { w += font * 0.5; i += 2; }
  }
  return w;
}

std::string TruncateEllipsis(const std::string& text, double font,
                             double max_w) {
  if (EstimateTextWidth(text, font) <= max_w) return text;
  std::string out;
  for (std::size_t i = 0; i < text.size();) {
    const unsigned char c = static_cast<unsigned char>(text[i]);
    const std::size_t len = c < 0x80 ? 1 : c >= 0xF0 ? 4 : c >= 0xE0 ? 3 : 2;
    if (EstimateTextWidth(out + text.substr(i, len) + "…", font) >
        max_w)
      break;
    out += text.substr(i, len);
    i += len;
  }
  return out + "…";
}

void EvalLayers(const EvalCtx& ctx, const Json& component,
                const Json& layers, const Frame& frame,
                const std::string& prefix,
                const std::vector<std::string>& states,
                const std::map<std::string, std::string>& variants,
                const std::map<std::string, std::string>& text_over,
                const std::map<std::string, Json>& inst_over,
                std::vector<std::string>* stack,
                std::vector<DrawCmd>* cmds);

void EvalComponent(const EvalCtx& ctx, const Json& component,
                   const Frame& frame, const std::string& prefix,
                   const std::vector<std::string>& states,
                   const std::map<std::string, std::string>& variants,
                   const std::map<std::string, std::string>& text_over,
                   const std::map<std::string, Json>& inst_over,
                   std::vector<std::string>* stack,
                   std::vector<DrawCmd>* cmds) {
  const Json* layers = LayersOf(component);
  if (!layers) return;
  EvalLayers(ctx, component, *layers, frame, prefix, states,
             variants, text_over, inst_over, stack, cmds);
}

void EvalLayers(const EvalCtx& ctx, const Json& component,
                const Json& layers, const Frame& frame,
                const std::string& prefix,
                const std::vector<std::string>& states,
                const std::map<std::string, std::string>& variants,
                const std::map<std::string, std::string>& text_over,
                const std::map<std::string, Json>& inst_over,
                std::vector<std::string>* stack,
                std::vector<DrawCmd>* cmds) {
  int text_layers = 0;
  for (const Json& layer : layers.arr)
    if (layer.Text("kind") == "text") ++text_layers;
  for (const Json& layer : layers.arr) {
    const std::string id = layer.Text("id");
    const std::string full_id = prefix.empty() ? id : prefix + "/" + id;
    const auto over_it = inst_over.find(id);
    const Json eff = EffectiveLayer(
        component, layer, variants, states,
        over_it != inst_over.end() ? &over_it->second : nullptr);
    const std::string kind = eff.Text("kind");
    if (!eff.BoolOr("visible", true)) continue;
    double opacity = eff.Num("opacity", 1.0);
    const KeyframeState kf =
        KeyframeAt(component, id, ctx.progress);
    if (kf.opacity >= 0) opacity *= kf.opacity;
    if (opacity <= 0.001) continue;
    const Json* constraints = eff.Get("constraints");

    if (kind == "group") {
      if (const Json* children = eff.Get("layers");
          children && children->IsArr())
        EvalLayers(ctx, component, *children, frame, full_id,
                   states, variants, text_over, inst_over, stack,
                   cmds);
      continue;
    }
    if (kind == "text") {
      DrawCmd cmd;
      cmd.kind = DrawCmd::Kind::Text;
      cmd.layer_id = full_id;
      const std::string bind = eff.Text("bind");
      const std::string slot = eff.Text("slot");
      std::string text = eff.Text("text", eff.Text("defaultText"));
      if (text.empty() && !bind.empty())
        text = PropertyDefault(component, bind);
      const auto by_bind = text_over.find(bind);
      const auto by_slot = text_over.find(slot);
      const auto star = text_over.find("*");
      if (!bind.empty() && by_bind != text_over.end())
        text = by_bind->second;
      else if (!slot.empty() && by_slot != text_over.end())
        text = by_slot->second;
      else if (star != text_over.end() && text_layers == 1)
        text = star->second;
      Rect rect{0, 0, frame.dw, frame.dh};
      RectOf(eff.Get("rect"), &rect);
      cmd.rect = MapRect(frame, constraints, rect);
      const Json* style = TextStyleOf(ctx.scene, component, eff);
      cmd.font_size = TextFontSize(ctx.scene, eff);
      if (rect.h > 0)
        cmd.font_size *= cmd.rect.h / rect.h;
      cmd.letter_spacing =
          eff.Num("letterSpacing",
                  style ? style->Num("letterSpacing") : 0.0);
      cmd.overflow = eff.Text(
          "overflow", style ? style->Text("overflow") : "");
      cmd.max_lines = static_cast<int>(eff.Num(
          "maxLines", style ? style->Num("maxLines") : 0));
      if (cmd.overflow == "ellipsis")
        text = TruncateEllipsis(text, cmd.font_size, cmd.rect.w);
      else if (cmd.overflow == "shrink" && cmd.rect.w > 0) {
        const double est = EstimateTextWidth(text, cmd.font_size);
        if (est > cmd.rect.w)
          cmd.font_size *= cmd.rect.w / est;
      }
      cmd.text = text;
      long long argb = 0;
      if (!ResolvePaint(eff.Get("fill"), ctx.tokens, &argb)) {
        const std::string color_token =
            style ? style->Text("colorToken") : "";
        const auto it = color_token.empty()
                            ? ctx.tokens.find("onPrimary")
                            : ctx.tokens.find(color_token);
        argb = it != ctx.tokens.end() ? it->second : -1;
      }
      cmd.argb = WithAlpha(argb, opacity);
      if (!cmd.text.empty()) cmds->push_back(std::move(cmd));
      continue;
    }
    if (kind == "instance") {
      const std::string child_id = eff.Text("component");
      const auto child_it = ctx.scene.components.find(child_id);
      if (child_it == ctx.scene.components.end()) continue;
      if (std::find(stack->begin(), stack->end(), child_id) !=
          stack->end())
        continue;  // cycle: validation names it (instance-cycle)
      Rect rect{0, 0, frame.dw, frame.dh};
      RectOf(eff.Get("rect"), &rect);
      const Rect mapped = MapRect(frame, constraints, rect);
      EmitShadow(ctx, eff, RectPolygon(mapped), frame, full_id,
                 opacity, cmds);
      const Json& child = child_it->second;
      double cdw = mapped.w, cdh = mapped.h;
      PairOf(child.Get("designSize"), &cdw, &cdh);
      Frame child_frame{cdw, cdh, mapped.w, mapped.h, mapped.x,
                        mapped.y};
      std::vector<std::string> child_states = states;
      if (const Json* st = eff.Get("state")) {
        child_states.clear();
        if (st->kind == Json::Kind::Str)
          child_states.push_back(st->str);
        else if (st->IsArr())
          for (const Json& s : st->arr)
            if (s.kind == Json::Kind::Str)
              child_states.push_back(s.str);
        EvalOptions tmp;
        tmp.states = child_states;
        child_states = CanonicalStates(tmp);
      }
      std::map<std::string, std::string> child_variants = variants;
      if (const Json* v = eff.Get("variants"); v && v->IsObj())
        for (const auto& [k, value] : v->obj)
          if (value.kind == Json::Kind::Str)
            child_variants[k] = value.str;
      std::map<std::string, std::string> child_text = text_over;
      if (const Json* props = eff.Get("properties");
          props && props->IsObj())
        for (const auto& [k, value] : props->obj) {
          if (value.kind == Json::Kind::Str)
            child_text[k] = value.str;
          else if (value.kind == Json::Kind::Num)
            child_text[k] = std::to_string(
                static_cast<long long>(value.num));
        }
      std::map<std::string, Json> child_over;
      if (const Json* over = eff.Get("overrides");
          over && over->IsObj())
        for (const auto& [k, value] : over->obj)
          child_over[k] = value;
      stack->push_back(child_id);
      EvalComponent(ctx, child, child_frame, full_id, child_states,
                    child_variants, child_text, child_over, stack,
                    cmds);
      stack->pop_back();
      continue;
    }
    if (kind == "icon") {
      const std::string icon_name = eff.Text("icon");
      const Json* icons = ctx.scene.envelope.Get("icons");
      const Json* icon = icons ? icons->Get(icon_name.c_str())
                               : nullptr;
      if (!icon) continue;
      Rect rect{0, 0, 24, 24};
      RectOf(eff.Get("rect"), &rect);
      const Rect mapped = MapRect(frame, constraints, rect);
      EmitShadow(ctx, eff, RectPolygon(mapped), frame, full_id,
                 opacity, cmds);
      double vb_w = 24, vb_h = 24, vb_x = 0, vb_y = 0;
      if (const Json* vb = icon->Get("viewBox");
          vb && vb->IsArr() && vb->arr.size() >= 2) {
        if (vb->arr.size() >= 4) {
          vb_x = vb->arr[0].num; vb_y = vb->arr[1].num;
          vb_w = vb->arr[2].num; vb_h = vb->arr[3].num;
        } else {
          vb_w = vb->arr[0].num; vb_h = vb->arr[1].num;
        }
      }
      if (const Json* icon_layers = icon->Get("layers");
          icon_layers && icon_layers->IsArr())
        for (const Json& icon_layer : icon_layers->arr) {
          std::vector<Point> pts;
          for (const Point& p : LayerPolygon(icon_layer))
            pts.push_back(
                {mapped.x + (p.x - vb_x) * mapped.w / vb_w,
                 mapped.y + (p.y - vb_y) * mapped.h / vb_h});
          const std::string icon_id =
              full_id + "/" + icon_layer.Text("id", "path");
          const Json* fill = eff.Get("fill")
                                 ? eff.Get("fill")
                                 : icon_layer.Get("fill");
          EmitFill(ctx, fill, pts, icon_id, opacity, cmds);
          EmitStroke(ctx, icon_layer.Get("stroke"), pts, frame,
                     icon_id, opacity, cmds);
        }
      continue;
    }
    if (kind == "image") {
      Rect rect{0, 0, frame.dw, frame.dh};
      RectOf(eff.Get("rect"), &rect);
      const Rect mapped = MapRect(frame, constraints, rect);
      EmitShadow(ctx, eff, RectPolygon(mapped), frame, full_id,
                 opacity, cmds);
      // Editor core has no bitmap decoder: the actual rect is
      // rendered with the declared fill / surface token so the
      // preview geometry is truthful (named in P1-REPORT §3).
      if (eff.Get("fill")) {
        EmitFill(ctx, eff.Get("fill"), RectPolygon(mapped),
                 full_id, opacity, cmds);
      } else {
        DrawCmd cmd;
        cmd.kind = DrawCmd::Kind::Fill;
        cmd.layer_id = full_id;
        cmd.points = RectPolygon(mapped);
        const auto it = ctx.tokens.find("surface");
        cmd.argb = WithAlpha(it != ctx.tokens.end() ? it->second : 0,
                             opacity);
        cmds->push_back(std::move(cmd));
      }
      continue;
    }
    // Path-like layer (kind path / roundRect / shape-bearing).
    const std::vector<Point> design_points =
        ShapePointsAt(component, eff, ctx.progress);
    if (design_points.empty()) continue;
    const std::vector<Point> points =
        MapPoints(frame, constraints, design_points);
    EmitShadow(ctx, eff, points, frame, full_id, opacity, cmds);
    EmitFill(ctx, eff.Get("fill"), points, full_id, opacity, cmds);
    EmitStroke(ctx, eff.Get("stroke"), points, frame, full_id,
               opacity, cmds);
  }
}

}  // namespace

std::vector<DrawCmd> Evaluate(const Scene& scene,
                              const EvalOptions& options) {
  std::vector<DrawCmd> cmds;
  if (!scene.valid) return cmds;
  EvalCtx ctx{scene, ResolveTokens(scene, options.dark),
              std::clamp(options.progress, 0.0, 1.0)};
  Frame frame{scene.design_w, scene.design_h,
              options.size_w > 0 ? options.size_w : scene.design_w,
              options.size_h > 0 ? options.size_h : scene.design_h,
              0, 0};
  std::vector<std::string> stack{scene.id};
  EvalComponent(ctx, scene.component, frame, "",
                CanonicalStates(options), options.variants,
                options.text_overrides, {}, &stack, &cmds);
  return cmds;
}

bool HitTest(const Scene& scene, const EvalOptions& options,
             double x, double y) {
  const Json* areas = scene.component.Get("hitAreas");
  if (!areas || !areas->IsArr()) return false;
  const std::vector<DrawCmd> cmds = Evaluate(scene, options);
  const double sx = options.size_w > 0 && scene.design_w > 0
                        ? options.size_w / scene.design_w : 1.0;
  const double sy = options.size_h > 0 && scene.design_h > 0
                        ? options.size_h / scene.design_h : 1.0;
  for (const Json& area : areas->arr) {
    Rect rect;
    if (RectOf(area.Get("rect"), &rect)) {
      if (x >= rect.x * sx && x <= (rect.x + rect.w) * sx &&
          y >= rect.y * sy && y <= (rect.y + rect.h) * sy)
        return true;
      continue;
    }
    const std::string follow = area.Text("follow");
    if (follow.empty() || follow == "rect") continue;
    for (const DrawCmd& cmd : cmds) {
      if ((cmd.kind != DrawCmd::Kind::Fill &&
           cmd.kind != DrawCmd::Kind::Gradient) ||
          (cmd.layer_id != follow &&
           cmd.layer_id.rfind(follow + "/", 0) != 0))
        continue;
      bool inside = false;
      const auto& pts = cmd.points;
      if (pts.size() < 3) continue;
      for (std::size_t a = 0, b = pts.size() - 1; a < pts.size();
           b = a++) {
        if ((pts[a].y > y) != (pts[b].y > y) &&
            x < (pts[b].x - pts[a].x) * (y - pts[a].y) /
                        (pts[b].y - pts[a].y) +
                    pts[a].x)
          inside = !inside;
      }
      if (inside) return true;
    }
  }
  return false;
}

PreviewFit FitPreview(double rect_w, double rect_h, double design_w,
                      double design_h, double padding) {
  PreviewFit fit;
  if (design_w <= 0 || design_h <= 0) return fit;
  const double avail_w = std::max(1.0, rect_w - padding);
  const double avail_h = std::max(1.0, rect_h - padding);
  fit.scale = std::min(avail_w / design_w, avail_h / design_h);
  fit.w = design_w * fit.scale;
  fit.h = design_h * fit.scale;
  fit.ox = (rect_w - fit.w) / 2.0;
  fit.oy = (rect_h - fit.h) / 2.0;
  return fit;
}

std::pair<double, double> ResolveNodeSize(double declared_w,
                                          double declared_h,
                                          const Scene& scene) {
  return {declared_w > 0 ? declared_w : scene.design_w,
          declared_h > 0 ? declared_h : scene.design_h};
}

// --------------------------------------- completeness (§8.6)
namespace {

bool IsInteractive(const Json& comp) {
  if (const Json* events = comp.Get("events");
      events && events->IsArr() && !events->arr.empty())
    return true;
  if (const Json* areas = comp.Get("hitAreas");
      areas && areas->IsArr() && !areas->arr.empty())
    return true;
  if (const Json* sem = comp.Get("semantics"); sem && sem->IsObj()) {
    if (sem->BoolOr("focusable")) return true;
    const std::string role = sem->Text("role");
    return role == "button" || role == "switch" ||
           role == "checkbox" || role == "slider" ||
           role == "textbox" || role == "link" || role == "tab" ||
           role == "radio";
  }
  return false;
}

void WalkLayers(const Json& layers,
                std::vector<const Json*>* out) {
  if (!layers.IsArr()) return;
  for (const Json& layer : layers.arr) {
    out->push_back(&layer);
    if (const Json* children = layer.Get("layers");
        children && children->IsArr())
      WalkLayers(*children, out);
  }
}

std::vector<const Json*> AllLayers(const Json& comp) {
  std::vector<const Json*> out;
  if (const Json* layers = comp.Get("layers")) WalkLayers(*layers, &out);
  return out;
}

// Paint references in one paint object: token names + whether a
// literal colour is written instead of a token.
void PaintRefs(const Json* paint, std::vector<std::string>* tokens,
               bool* hardcoded) {
  if (!paint) return;
  if (paint->kind == Json::Kind::Str &&
      !paint->str.empty() && paint->str[0] == '#')
    *hardcoded = true;
  if (!paint->IsObj()) return;
  if (!paint->Text("token").empty())
    tokens->push_back(paint->Text("token"));
  if (paint->Get("color")) *hardcoded = true;
  if (const Json* gradient = paint->Get("gradient");
      gradient && gradient->IsObj())
    if (const Json* stops = gradient->Get("stops");
        stops && stops->IsArr())
      for (const Json& stop : stops->arr) PaintRefs(&stop, tokens, hardcoded);
}

std::pair<double, double> DesignSizeOf(const Json& comp) {
  double w = 0, h = 0;
  PairOf(comp.Get("designSize"), &w, &h);
  return {w, h};
}

}  // namespace

bool ValidationReport::ok() const { return errors() == 0; }
int ValidationReport::errors() const {
  int n = 0;
  for (const auto& i : issues) if (i.severity == "error") ++n;
  return n;
}
int ValidationReport::warnings() const {
  int n = 0;
  for (const auto& i : issues) if (i.severity == "warning") ++n;
  return n;
}
bool ValidationReport::HasCode(const std::string& code) const {
  for (const auto& i : issues) if (i.code == code) return true;
  return false;
}

ValidationReport ValidateLibrary(
    const Json& library,
    const std::map<std::string, Json>& components,
    const std::vector<std::string>& target_capabilities) {
  ValidationReport report;
  auto add = [&](const std::string& code, const std::string& comp,
                 const std::string& location,
                 const std::string& severity,
                 const std::string& message) {
    report.issues.push_back({code, comp, location, severity, message});
  };
  // Token tables per theme (flat table counts for both).
  std::map<std::string, std::vector<std::string>> theme_tokens;
  for (const char* theme : {"light", "dark"}) {
    if (const Json* tokens = library.Get("tokens")) {
      const Json* table = tokens->Get(theme);
      if (!table) table = tokens;
      if (table && table->IsObj())
        for (const auto& [name, value] : table->obj)
          if (value.kind == Json::Kind::Str)
            theme_tokens[theme].push_back(name);
    }
  }
  auto token_known = [&](const std::string& theme,
                         const std::string& name) {
    const auto& names = theme_tokens[theme];
    return std::find(names.begin(), names.end(), name) != names.end();
  };
  const Json* budgets = library.Get("budgets");
  const double max_layers = budgets ? budgets->Num("maxLayers", 64) : 64;
  const double max_vertices =
      budgets ? budgets->Num("maxVertices", 4096) : 4096;
  const double max_shadow =
      budgets ? budgets->Num("maxShadowArea", 200000) : 200000;
  const Json* icons = library.Get("icons");
  const Json* motions = library.Get("motions");
  std::vector<std::string> inferred_caps;
  auto infer = [&](const std::string& cap) {
    if (std::find(inferred_caps.begin(), inferred_caps.end(), cap) ==
        inferred_caps.end())
      inferred_caps.push_back(cap);
  };
  int interactive_count = 0;

  for (const auto& [comp_id, comp] : components) {
    const bool interactive = IsInteractive(comp);
    if (interactive) ++interactive_count;
    const auto layers = AllLayers(comp);
    // 1. State completeness.
    if (interactive) {
      std::vector<std::string> declared;
      if (const Json* states = comp.Get("states");
          states && states->IsArr())
        for (const Json& s : states->arr)
          if (s.kind == Json::Kind::Str) declared.push_back(s.str);
      if (const Json* over = comp.Get("stateOverrides");
          over && over->IsObj())
        for (const auto& [name, value] : over->obj) {
          (void)value;
          declared.push_back(name);
        }
      for (const char* need : {"pressed", "disabled", "focused"})
        if (std::find(declared.begin(), declared.end(), need) ==
            declared.end())
          add("missing-state", comp_id, std::string("states/") + need,
              "warning",
              std::string("交互组件缺") + need + "态长相");
      for (const std::string& name : declared) {
        bool known = false;
        for (const char* s : kStateOrder) known = known || name == s;
        if (!known)
          add("unknown-state", comp_id, "states/" + name, "warning",
              "状态名不在全状态集内：" + name);
      }
    }
    // Variant axis sanity.
    if (const Json* axes = comp.Get("variantAxes");
        axes && axes->IsArr() && !axes->arr.empty()) {
      infer("variantAxis");
      for (const Json& axis : axes->arr) {
        const std::string def = axis.Text("default");
        bool ok = def.empty();
        if (const Json* values = axis.Get("values");
            values && values->IsArr())
          for (const Json& v : values->arr)
            if (v.kind == Json::Kind::Str && v.str == def) ok = true;
        if (!ok)
          add("unknown-variant-value", comp_id,
              "variantAxes/" + axis.Text("id"), "error",
              "变体轴默认值不在 values 内：" + def);
      }
    }
    double vertices = 0, shadow_area = 0;
    for (const Json* layer : layers) {
      const std::string lid = layer->Text("id");
      const std::string kind = layer->Text("kind");
      // 2. Tokens / hardcoded colours.
      for (const char* field : {"fill", "stroke", "shadow"}) {
        std::vector<std::string> refs;
        bool hardcoded = false;
        PaintRefs(layer->Get(field), &refs, &hardcoded);
        for (const std::string& name : refs)
          for (const char* theme : {"light", "dark"})
            if (!token_known(theme, name))
              add("missing-token", comp_id,
                  lid + "/" + field + "/" + name, "error",
                  std::string(theme) + " 主题缺令牌 " + name);
        if (hardcoded)
          add("hardcoded-color", comp_id, lid + "/" + field,
              "warning", "图层写死颜色未引令牌");
      }
      if (const Json* fill = layer->Get("fill");
          fill && fill->IsObj() && fill->Get("gradient"))
        infer("gradientFill");
      if (layer->Get("shadow")) infer("shadow");
      if (layer->Get("backdropBlur") || layer->Get("backdrop"))
        infer("backdropBlur");
      // 3/4. Text policy + density thresholds.
      if (kind == "text") {
        std::string overflow = layer->Text("overflow");
        double font = layer->Num("fontSize", 0);
        if (const Json* styles = library.Get("textStyles"))
          if (const Json* style = styles->Get(layer->Text("style").c_str())) {
            if (overflow.empty()) overflow = style->Text("overflow");
            if (font <= 0) font = style->Num("fontSize", 0);
            const std::string ct = style->Text("colorToken");
            if (!ct.empty())
              for (const char* theme : {"light", "dark"})
                if (!token_known(theme, ct))
                  add("missing-token", comp_id,
                      lid + "/colorToken/" + ct, "error",
                      std::string(theme) + " 主题缺令牌 " + ct);
          }
        if (overflow.empty())
          add("text-overflow-policy", comp_id, lid, "warning",
              "文字图层无溢出策略（overflow）");
        if (font > 0 && font < 11)
          add("small-text", comp_id, lid, "warning",
              "字号小于 11dp，小尺寸下不可辨");
      }
      if (const Json* stroke = layer->Get("stroke");
          stroke && stroke->IsObj()) {
        const double w = stroke->Num("width", 1.0);
        if (w > 0 && w < 1.0)
          add("small-stroke", comp_id, lid, "warning",
              "描边小于 1dp，小尺寸下不可辨");
      }
      // References (item 10) + capability inference (item 11).
      if (kind == "instance") {
        infer("nestedInstance");
        const std::string child = layer->Text("component");
        if (!components.count(child))
          add("unknown-instance", comp_id, lid, "error",
              "嵌套实例引用不存在的组件：" + child);
      }
      if (kind == "icon") {
        infer("iconDraw");
        const std::string icon = layer->Text("icon");
        if (!icons || !icons->Get(icon.c_str()))
          add("unknown-icon", comp_id, lid, "error",
              "图标引用不存在：" + icon);
      }
      // 8. Budgets (vertices / shadow area accumulation).
      if (const Json* shape = layer->Get("shape"); shape && shape->IsObj()) {
        if (const Json* anchors = shape->Get("anchors");
            anchors && anchors->IsArr())
          vertices += static_cast<double>(anchors->arr.size());
        if (const Json* points = shape->Get("points");
            points && points->IsArr())
          vertices += static_cast<double>(points->arr.size());
      }
      if (const Json* shadow = layer->Get("shadow");
          shadow && shadow->IsObj()) {
        const auto [dw, dh] = DesignSizeOf(comp);
        const double blur = shadow->Num("blur");
        shadow_area += (dw + 2 * blur) * (dh + 2 * blur);
      }
    }
    if (static_cast<double>(layers.size()) > max_layers)
      add("budget-layers", comp_id, "layers", "warning",
          "图层数超预算");
    if (vertices > max_vertices)
      add("budget-vertices", comp_id, "layers", "warning",
          "顶点数超预算");
    if (shadow_area > max_shadow)
      add("budget-shadow-area", comp_id, "layers", "warning",
          "阴影面积超预算");
    // 5/9. Accessibility + semantic bridge reachability.
    if (interactive) {
      const Json* sem = comp.Get("semantics");
      const std::string role = sem ? sem->Text("role") : "";
      if (role.empty())
        add("missing-role", comp_id, "semantics/role", "error",
            "交互组件缺无障碍角色");
      const bool has_label =
          sem && (!sem->Text("label").empty() ||
                  !sem->Text("labelFrom").empty());
      if (!has_label)
        add("missing-label", comp_id, "semantics/label", "error",
            "交互组件缺无障碍标签");
      if (!sem || sem->Text("stableId").empty())
        add("missing-stable-id", comp_id, "semantics/stableId",
            "warning", "交互组件无语义桥稳定标识");
      bool small = false;
      if (const Json* areas = comp.Get("hitAreas");
          areas && areas->IsArr())
        for (const Json& area : areas->arr) {
          Rect rect;
          if (RectOf(area.Get("rect"), &rect) &&
              (rect.w < 44 || rect.h < 44))
            small = true;
        }
      const auto [dw, dh] = DesignSizeOf(comp);
      if (dw > 0 && dh > 0 && (dw < 44 || dh < 44)) small = true;
      if (small)
        add("small-hit-target", comp_id, "hitAreas", "warning",
            "点击区小于最小触摸目标 44dp");
    }
    // 7. Reduced motion + motion references.
    if (const Json* animations = comp.Get("animations");
        animations && animations->IsArr())
      for (const Json& anim : animations->arr) {
        const std::string motion = anim.Text("motion");
        if (!motion.empty() &&
            (!motions || !motions->Get(motion.c_str())))
          add("unknown-motion", comp_id,
              "animations/" + anim.Text("id"), "error",
              "动效引用不存在：" + motion);
        bool infinite = false;
        if (const Json* loop = anim.Get("loop"); loop && loop->IsObj()) {
          const Json* count = loop->Get("count");
          infinite = count && count->kind == Json::Kind::Str &&
                     count->str == "infinite";
        }
        const bool large = anim.Num("durationMs") > 2000;
        if ((infinite || large) &&
            anim.Text("reducedMotion") != "final")
          add("reduced-motion", comp_id,
              "animations/" + anim.Text("id"), "warning",
              "无限循环/长动画无减少动效替代终态");
      }
    // 10. Escape hatches + behaviour wiring.
    if (const Json* hatches = comp.Get("escapeHatches");
        hatches && hatches->IsArr())
      for (const Json& hatch : hatches->arr)
        add("escape-hatch", comp_id,
            "escapeHatches/" + hatch.Text("id"), "warning",
            "含逃生口挂点，导出须清单明示");
    // Known primitives = DESIGN §3.6 categories (gesture /
    // selection / numeric drag / layout / scroll / focus /
    // text+IME / overlay / semantics) in contract spellings.
    static const char* kPrimitives[] = {
        "tap", "longPress", "drag", "scroll", "toggle", "slider",
        "textInput", "focus", "hover", "swipe", "pinch", "select",
        "layout", "overlay", "semantics", "valueDrag"};
    if (const Json* behaviors = comp.Get("behaviors");
        behaviors && behaviors->IsArr())
      for (const Json& behavior : behaviors->arr) {
        const std::string prim = behavior.Text("primitive");
        bool known = false;
        for (const char* p : kPrimitives) known = known || prim == p;
        if (prim == "textInput") infer("imeComposition");
        if (!known)
          add("unwired-behavior", comp_id, "behaviors/" + prim,
              "error", "声明了未接线行为原语：" + prim);
      }
  }
  // Instance cycles (item 10, whole-library graph).
  {
    std::map<std::string, std::vector<std::string>> edges;
    for (const auto& [comp_id, comp] : components)
      for (const Json* layer : AllLayers(comp))
        if (layer->Text("kind") == "instance" &&
            components.count(layer->Text("component")))
          edges[comp_id].push_back(layer->Text("component"));
    std::map<std::string, int> mark;  // 0 unvisited 1 in-stack 2 done
    std::function<void(const std::string&)> visit =
        [&](const std::string& node) {
          mark[node] = 1;
          for (const std::string& next : edges[node]) {
            if (mark[next] == 1)
              add("instance-cycle", node, "instance/" + next, "error",
                  "嵌套实例引用成环：" + node + " -> " + next);
            else if (mark[next] == 0)
              visit(next);
          }
          mark[node] = 2;
        };
    for (const auto& [comp_id, comp] : components) {
      (void)comp;
      if (mark[comp_id] == 0) visit(comp_id);
    }
  }
  // 6. Focus order.
  {
    const Json* order = library.Get("focusOrder");
    const bool has_order =
        order && order->IsArr() && !order->arr.empty();
    if (interactive_count > 1 && !has_order)
      add("missing-focus-order", "", "focusOrder", "warning",
          "可聚焦组件集未声明焦点顺序");
    if (has_order) {
      std::vector<std::string> seen;
      for (const Json& entry : order->arr) {
        if (entry.kind != Json::Kind::Str) continue;
        if (!components.count(entry.str))
          add("focus-order-unknown", "", "focusOrder/" + entry.str,
              "error", "焦点顺序引用不存在的组件");
        if (std::find(seen.begin(), seen.end(), entry.str) !=
            seen.end())
          add("focus-order-cycle", "", "focusOrder/" + entry.str,
              "error", "焦点顺序重复/成环：" + entry.str);
        seen.push_back(entry.str);
      }
    }
  }
  // 10. Library structure.
  if (!library.Get("root"))
    add("missing-root", "", "root", "error", "库无根容器声明");
  {
    const Json* examples = library.Get("examples");
    if (!examples || !examples->IsArr() || examples->arr.empty())
      add("missing-example", "", "examples", "warning", "库无示例");
    else
      for (const Json& entry : examples->arr)
        if (entry.kind == Json::Kind::Str &&
            !components.count(entry.str))
          add("unknown-example", "", "examples/" + entry.str,
              "error", "示例引用不存在的组件");
  }
  if (const Json* deps = library.Get("dependencies");
      deps && deps->IsArr())
    for (const Json& dep : deps->arr)
      if (dep.Text("version").empty())
        add("dependency-unlocked", "",
            "dependencies/" + dep.Text("id"), "warning",
            "依赖未锁定版本：" + dep.Text("id"));
  // 11. Target capabilities.
  if (target_capabilities.empty()) {
    report.not_checked.push_back(
        "target-capability(§8.6-11:未选目标,工具侧导出时判)");
  } else {
    auto has_cap = [&](const std::string& cap) {
      return std::find(target_capabilities.begin(),
                       target_capabilities.end(), cap) !=
             target_capabilities.end();
    };
    std::vector<std::string> required = inferred_caps;
    if (const Json* caps = library.Get("capabilities");
        caps && caps->IsObj()) {
      if (const Json* req = caps->Get("required");
          req && req->IsArr())
        for (const Json& c : req->arr)
          if (c.kind == Json::Kind::Str &&
              std::find(required.begin(), required.end(), c.str) ==
                  required.end())
            required.push_back(c.str);
      if (const Json* opt = caps->Get("optional");
          opt && opt->IsArr())
        for (const Json& c : opt->arr)
          if (c.kind == Json::Kind::Str && !has_cap(c.str))
            add("capability-degraded", "", "capabilities/" + c.str,
                "warning", "可选能力降级：" + c.str);
    }
    for (const std::string& cap : required)
      if (!has_cap(cap))
        add("missing-capability", "", "capabilities/" + cap, "error",
            "目标缺必需能力：" + cap);
  }
  // Named tool/device-side remainder (never counted as passed).
  report.not_checked.push_back(
      "density-device(§8.6-4:真机可辨性,编辑器只判dp阈值)");
  report.not_checked.push_back(
      "preview-matrix(§8.4:主题/状态/scrub/尺寸/长文字实际帧对照,工具侧)");
  report.not_checked.push_back(
      "frame-budget(§8.6-8:帧时/脏区实测,工具侧;编辑器只判静态预算)");
  report.not_checked.push_back(
      "focus-runtime(§8.6-6:运行时焦点遍历,真机/工具侧)");
  return report;
}

// ------------------------------------------------------------ editor
std::string DefaultLibraryDir() {
  return "/sdcard/AsterIDE/drawn-minilib";
}

void DrawnEditor::SetMessage(std::string text, bool is_error) {
  message = std::move(text);
  message_error = is_error;
}

bool DrawnEditor::LoadLibrary(const std::string& dir,
                              std::string* error) {
  auto fail = [&](const std::string& what) {
    if (error) *error = what;
    SetMessage(what, true);
    return false;
  };
  library_dir = dir;
  library = Json{};
  component_ids.clear();
  components.clear();
  library_dirty = false;
  std::string library_text;
  if (ReadFile(dir + "/library.json", &library_text)) {
    std::string parse_error;
    if (!ParseJson(library_text, &library, &parse_error))
      return fail("library.json 解析失败：" + parse_error);
    if (const Json* comps = library.Get("components");
        comps && comps->IsArr()) {
      for (const Json& entry : comps->arr) {
        if (entry.kind == Json::Kind::Str)
          component_ids.push_back(entry.str);
        else if (entry.IsObj())
          component_ids.push_back(
              entry.Text("file", entry.Text("id")));
      }
    }
  }
  if (component_ids.empty()) {
    std::error_code ec;
    const std::filesystem::path components_dir =
        std::filesystem::path(dir) / "components";
    if (std::filesystem::is_directory(components_dir, ec)) {
      for (const auto& entry :
           std::filesystem::directory_iterator(components_dir, ec)) {
        if (entry.path().extension() == ".json")
          component_ids.push_back(
              entry.path().stem().string());
      }
      std::sort(component_ids.begin(), component_ids.end());
    }
  }
  if (component_ids.empty())
    return fail("目录中没有组件：" + dir +
                "（需 library.json + components/<id>.json）");
  // Load every component (P1 multi-component library): nested
  // instances, switching and token follow need the whole set.
  std::vector<std::string> loaded_ids;
  for (const std::string& id : component_ids) {
    const std::string path = dir + "/components/" + id + ".json";
    std::string text;
    if (!ReadFile(path, &text))
      return fail("无法读取组件文件：" + path);
    Json comp;
    std::string parse_error;
    if (!ParseJson(text, &comp, &parse_error))
      return fail("组件解析失败：" + parse_error);
    if (comp.Text("id").empty()) comp.Set("id", Json::StrOf(id));
    loaded_ids.push_back(comp.Text("id"));
    components[comp.Text("id")] = std::move(comp);
  }
  component_ids = loaded_ids;
  loaded = true;
  dirty = false;
  std::string open_error;
  if (!OpenComponent(component_ids.front(), &open_error))
    return fail(open_error);
  SetMessage("已打开 " + component_id + "（" + dir + "，共 " +
             std::to_string(component_ids.size()) + " 个组件）");
  return true;
}

bool DrawnEditor::OpenComponent(const std::string& id,
                                std::string* error) {
  const auto it = components.find(id);
  if (it == components.end()) {
    if (error) *error = "组件不存在：" + id;
    return false;
  }
  if (loaded && !component_id.empty())
    components[component_id] = component;  // stash unsaved edits
  component_id = id;
  component = it->second;
  component_path = library_dir + "/components/" + id + ".json";
  selected_layer.clear();
  if (const Json* layers = LayersOf(component);
      layers && !layers->arr.empty())
    selected_layer = layers->arr.front().Text("id");
  loaded = true;
  return true;
}

bool DrawnEditor::Save(std::string* error) {
  if (!loaded) {
    if (error) *error = "尚未打开组件";
    return false;
  }
  components[component_id] = component;
  std::string write_error;
  if (!WriteFileAtomic(component_path, CanonicalJson(component),
                       &write_error)) {
    if (error) *error = write_error;
    SetMessage(write_error, true);
    return false;
  }
  if (library_dirty && library.IsObj()) {
    if (!WriteFileAtomic(library_dir + "/library.json",
                         CanonicalJson(library), &write_error)) {
      if (error) *error = write_error;
      SetMessage(write_error, true);
      return false;
    }
    library_dirty = false;
  }
  dirty = false;
  SetMessage("已保存到 " + component_path);
  return true;
}

Scene DrawnEditor::SceneFor(const std::string& id) const {
  Scene scene;
  const auto it = components.find(id);
  if (it == components.end()) return scene;
  Json envelope = Json::ObjOf({});
  if (library.IsObj()) envelope = library;
  Json comps = Json::ObjOf({});
  for (const auto& [cid, comp] : components) comps.Set(cid, comp);
  if (id == component_id) comps.Set(id, component);
  envelope.Set("components", comps);
  envelope.Set("component",
               id == component_id ? component : it->second);
  ParseScene(envelope, &scene, nullptr);
  return scene;
}

Scene DrawnEditor::CurrentScene() const {
  return SceneFor(component_id);
}

EvalOptions DrawnEditor::Options() const {
  EvalOptions options;
  options.dark = dark;
  options.state = pressed && state == "normal" ? "pressed" : state;
  options.states = states;
  options.variants = variants;
  options.progress = progress;
  options.size_w = preview_w;
  options.size_h = preview_h;
  return options;
}

bool DrawnEditor::SetToken(const std::string& theme,
                           const std::string& name,
                           const std::string& hex,
                           std::string* error) {
  long long argb = 0;
  if ((theme != "light" && theme != "dark") ||
      !ParseColor(hex, &argb) || name.empty()) {
    if (error) *error = "令牌编辑无效：" + theme + "/" + name;
    return false;
  }
  if (!library.IsObj()) library = Json::ObjOf({});
  Json* tokens = library.GetMut("tokens");
  if (!tokens || !tokens->IsObj()) {
    library.Set("tokens", Json::ObjOf({}));
    tokens = library.GetMut("tokens");
  }
  Json* table = tokens->GetMut(theme.c_str());
  if (!table || !table->IsObj()) {
    tokens->Set(theme, Json::ObjOf({}));
    table = tokens->GetMut(theme.c_str());
  }
  table->Set(name, Json::StrOf(hex));
  library_dirty = true;
  dirty = true;
  SetMessage("令牌 " + theme + "/" + name + " = " + hex +
             "（全库引用跟随）");
  return true;
}

ValidationReport DrawnEditor::Validate(
    const std::vector<std::string>& target_capabilities) const {
  std::map<std::string, Json> all = components;
  if (!component_id.empty()) all[component_id] = component;
  return ValidateLibrary(library, all, target_capabilities);
}

std::vector<LayerInfo> DrawnEditor::Layers() const {
  std::vector<LayerInfo> out;
  if (const Json* layers = LayersOf(component)) {
    for (const Json& layer : layers->arr) {
      LayerInfo info;
      info.id = layer.Text("id");
      info.kind = layer.Text("kind");
      info.label = info.id + " · " + info.kind;
      if (info.kind == "text" && !layer.Text("slot").empty())
        info.label += " · 槽位 " + layer.Text("slot");
      out.push_back(std::move(info));
    }
  }
  return out;
}

const Json* DrawnEditor::FindLayer(const std::string& id) const {
  if (const Json* layers = LayersOf(component))
    for (const Json& layer : layers->arr)
      if (layer.Text("id") == id) return &layer;
  return nullptr;
}

Json* DrawnEditor::FindLayerMut(const std::string& id) {
  Json* layers = component.GetMut("layers");
  if (!layers || !layers->IsArr()) return nullptr;
  for (Json& layer : layers->arr)
    if (layer.Text("id") == id) return &layer;
  return nullptr;
}

std::string DrawnEditor::SelectedTextDefault() const {
  const Json* layer = FindLayer(selected_layer);
  if (!layer || layer->Text("kind") != "text") return "";
  std::string text = layer->Text("text", layer->Text("defaultText"));
  if (text.empty())
    text = PropertyDefault(component, layer->Text("bind"));
  return text;
}

std::string DrawnEditor::KeyframesSummary() const {
  const Json* animations = component.Get("animations");
  if (!animations || !animations->IsArr() || animations->arr.empty())
    return "无动画";
  std::string out;
  for (const Json& anim : animations->arr) {
    if (!out.empty()) out += "；";
    out += anim.Text("id", "动画") + "：";
    const Json* keyframes = anim.Get("keyframes");
    if (!keyframes || !keyframes->IsArr()) continue;
    bool first = true;
    for (const Json& kf : keyframes->arr) {
      if (!first) out += " → ";
      first = false;
      char buf[64];
      std::snprintf(buf, sizeof(buf), "%d%%",
                    static_cast<int>(kf.Num("at", 0) * 100 + 0.5));
      out += buf;
      bool seed = false, rest = false;
      double sx = 0, sy = 0;
      if (const Json* layers = kf.Get("layers")) {
        for (const auto& [layer_id, entry] : layers->obj) {
          (void)layer_id;
          double x = 0, y = 0;
          if (PairOf(entry.Get("seed"), &x, &y)) {
            seed = true; sx = x; sy = y;
          }
          if (entry.BoolOr("rest")) rest = true;
        }
      }
      if (seed) {
        char seed_buf[64];
        std::snprintf(seed_buf, sizeof(seed_buf), " 种子(%.0f,%.0f)",
                      sx, sy);
        out += seed_buf;
      } else if (rest) {
        out += " 静止形状";
      }
    }
  }
  return out;
}

bool DrawnEditor::HitFollowsShape() const {
  const Json* areas = component.Get("hitAreas");
  if (!areas || !areas->IsArr() || areas->arr.empty()) return false;
  const std::string follow = areas->arr.front().Text("follow");
  return !follow.empty() && follow != "rect";
}

namespace {

Json PointJson(double x, double y) {
  return Json::ArrOf({Json::NumOf(Round3(x)), Json::NumOf(Round3(y))});
}

std::string UniqueLayerId(const Json& component,
                          const std::string& base) {
  auto taken = [&](const std::string& id) {
    if (const Json* layers = LayersOf(component))
      for (const Json& layer : layers->arr)
        if (layer.Text("id") == id) return true;
    return false;
  };
  if (!taken(base)) return base;
  for (int k = 2;; ++k) {
    const std::string id = base + std::to_string(k);
    if (!taken(id)) return id;
  }
}

Json* EnsureLayers(Json* component) {
  Json* layers = component->GetMut("layers");
  if (!layers || !layers->IsArr()) {
    component->Set("layers", Json::ArrOf({}));
    layers = component->GetMut("layers");
  }
  return layers;
}

}  // namespace

bool DrawnEditor::AddAnchor(double x, double y, std::string* error) {
  if (!loaded) {
    if (error) *error = "尚未打开组件";
    return false;
  }
  Json* layer = FindLayerMut(selected_layer);
  if (!layer || layer->Text("kind") == "text" ||
      !layer->Get("shape") ||
      layer->Get("shape")->Text("type") == "roundRect") {
    const std::string id = UniqueLayerId(component, "shape");
    Json fresh = Json::ObjOf({
        {"fill", Json::ObjOf({{"token", Json::StrOf("primary")}})},
        {"id", Json::StrOf(id)},
        {"kind", Json::StrOf("path")},
        {"opacity", Json::NumOf(1)},
        {"shape",
         Json::ObjOf({
             {"anchors", Json::ArrOf({PointJson(x, y)})},
             {"closed", Json::BoolOf(true)},
             {"type", Json::StrOf("path")},
         })},
    });
    EnsureLayers(&component)->arr.push_back(std::move(fresh));
    selected_layer = id;
    dirty = true;
    SetMessage("新建路径图层 " + id + "，继续点选加锚点");
    return true;
  }
  Json* shape = layer->GetMut("shape");
  Json* anchors = shape->GetMut("anchors");
  if (!anchors || !anchors->IsArr()) {
    shape->Set("anchors", Json::ArrOf({}));
    anchors = shape->GetMut("anchors");
  }
  anchors->arr.push_back(PointJson(x, y));
  // Handles stay parallel to anchors when present: duplicate the
  // anchor as a corner handle pair for the new point.
  if (Json* handles = shape->GetMut("handles");
      handles && handles->IsArr()) {
    while (handles->arr.size() + 1 < anchors->arr.size()) {
      const Json& last_anchor =
          anchors->arr[handles->arr.size()];
      handles->arr.push_back(
          Json::ArrOf({last_anchor, last_anchor}));
    }
    handles->arr.push_back(
        Json::ArrOf({PointJson(x, y), PointJson(x, y)}));
  }
  dirty = true;
  char buf[96];
  std::snprintf(buf, sizeof(buf), "锚点 %zu @ (%.0f,%.0f)",
                anchors->arr.size(), x, y);
  SetMessage(buf);
  return true;
}

bool DrawnEditor::AddRoundRect(double cx, double cy,
                               std::string* error) {
  if (!loaded) {
    if (error) *error = "尚未打开组件";
    return false;
  }
  const std::string id = UniqueLayerId(component, "roundRect");
  Json fresh = Json::ObjOf({
      {"fill", Json::ObjOf({{"token", Json::StrOf("primary")}})},
      {"id", Json::StrOf(id)},
      {"kind", Json::StrOf("path")},
      {"opacity", Json::NumOf(1)},
      {"shape",
       Json::ObjOf({
           {"radius", Json::NumOf(12)},
           {"rect", Json::ArrOf({Json::NumOf(Round3(cx - 40)),
                                  Json::NumOf(Round3(cy - 18)),
                                  Json::NumOf(80),
                                  Json::NumOf(36)})},
           {"type", Json::StrOf("roundRect")},
       })},
  });
  EnsureLayers(&component)->arr.push_back(std::move(fresh));
  selected_layer = id;
  dirty = true;
  SetMessage("已添加圆角矩形图层 " + id);
  return true;
}

bool DrawnEditor::SetSelectedTextDefault(const std::string& text,
                                         std::string* error) {
  Json* layer = FindLayerMut(selected_layer);
  if (!layer || layer->Text("kind") != "text") {
    if (error) *error = "请先选中文字图层";
    SetMessage("请先选中文字图层", true);
    return false;
  }
  layer->Set("text", Json::StrOf(text));
  const std::string bind = layer->Text("bind");
  if (!bind.empty()) {
    if (Json* props = component.GetMut("properties");
        props && props->IsArr()) {
      for (Json& prop : props->arr)
        if (prop.Text("id") == bind)
          prop.Set("default", Json::StrOf(text));
    }
  }
  dirty = true;
  SetMessage("槽位默认文本已改为「" + text + "」");
  return true;
}

bool DrawnEditor::ToggleHitFollow(std::string* error) {
  if (!loaded) {
    if (error) *error = "尚未打开组件";
    return false;
  }
  Json* areas = component.GetMut("hitAreas");
  if (!areas || !areas->IsArr() || areas->arr.empty()) {
    std::string follow = selected_layer;
    if (follow.empty() ||
        (FindLayer(follow) &&
         FindLayer(follow)->Text("kind") == "text")) {
      follow.clear();
      for (const LayerInfo& info : Layers())
        if (info.kind != "text") {
          follow = info.id;
          break;
        }
    }
    std::string event = "clicked";
    if (const Json* events = component.Get("events");
        events && events->IsArr() && !events->arr.empty())
      event = events->arr.front().Text("id", event);
    component.Set(
        "hitAreas",
        Json::ArrOf({Json::ObjOf({
            {"event", Json::StrOf(event)},
            {"follow", Json::StrOf(follow)},
        })}));
    dirty = true;
    SetMessage("点击区已标记：跟随形状 " + follow);
    return true;
  }
  Json& area = areas->arr.front();
  if (HitFollowsShape()) {
    Scene scene = CurrentScene();
    area.Set("follow", Json::StrOf("rect"));
    area.Set("rect",
             Json::ArrOf({Json::NumOf(0), Json::NumOf(0),
                          Json::NumOf(scene.design_w),
                          Json::NumOf(scene.design_h)}));
    SetMessage("点击区已切换为矩形（不跟随形状）");
  } else {
    std::string follow = selected_layer;
    if (follow.empty() ||
        (FindLayer(follow) &&
         FindLayer(follow)->Text("kind") == "text")) {
      follow.clear();
      for (const LayerInfo& info : Layers())
        if (info.kind != "text") {
          follow = info.id;
          break;
        }
    }
    area.Set("follow", Json::StrOf(follow));
    // Drop the rect form so follow is the single truth.
    area.obj.erase(
        std::remove_if(area.obj.begin(), area.obj.end(),
                       [](const auto& e) {
                         return e.first == "rect";
                       }),
        area.obj.end());
    SetMessage("点击区已切换为跟随形状 " + follow);
  }
  dirty = true;
  return true;
}

bool DrawnEditor::SetSeed(double x, double y, std::string* error) {
  if (!loaded) {
    if (error) *error = "尚未打开组件";
    return false;
  }
  std::string shape_layer = selected_layer;
  if (shape_layer.empty() ||
      (FindLayer(shape_layer) &&
       FindLayer(shape_layer)->Text("kind") == "text")) {
    shape_layer.clear();
    for (const LayerInfo& info : Layers())
      if (info.kind != "text") {
        shape_layer = info.id;
        break;
      }
  }
  if (shape_layer.empty()) {
    if (error) *error = "没有路径图层可设种子点";
    SetMessage("没有路径图层可设种子点", true);
    return false;
  }
  Json* animations = component.GetMut("animations");
  if (!animations || !animations->IsArr() ||
      animations->arr.empty()) {
    component.Set(
        "animations",
        Json::ArrOf({Json::ObjOf({
            {"durationMs", Json::NumOf(360)},
            {"id", Json::StrOf("appear")},
            {"keyframes", Json::ArrOf({})},
            {"trigger", Json::StrOf("appear")},
        })}));
    animations = component.GetMut("animations");
  }
  Json& anim = animations->arr.front();
  Json* keyframes = anim.GetMut("keyframes");
  if (!keyframes || !keyframes->IsArr()) {
    anim.Set("keyframes", Json::ArrOf({}));
    keyframes = anim.GetMut("keyframes");
  }
  Json* first = nullptr;
  bool has_rest = false;
  for (Json& kf : keyframes->arr) {
    if (kf.Num("at", -1) == 0) first = &kf;
    if (kf.Num("at", -1) == 1) has_rest = true;
  }
  if (!first) {
    keyframes->arr.insert(
        keyframes->arr.begin(),
        Json::ObjOf({{"at", Json::NumOf(0)},
                     {"layers", Json::ObjOf({})}}));
    first = &keyframes->arr.front();
  }
  Json* layers = first->GetMut("layers");
  if (!layers || !layers->IsObj()) {
    first->Set("layers", Json::ObjOf({}));
    layers = first->GetMut("layers");
  }
  Json entry = Json::ObjOf({});
  if (const Json* old = layers->Get(shape_layer.c_str()))
    entry = *old;
  entry.Set("seed", PointJson(x, y));
  layers->Set(shape_layer, std::move(entry));
  if (!has_rest) {
    Json rest_layers = Json::ObjOf(
        {{shape_layer,
          Json::ObjOf({{"rest", Json::BoolOf(true)}})}});
    keyframes->arr.push_back(Json::ObjOf(
        {{"at", Json::NumOf(1)}, {"layers", std::move(rest_layers)}}));
  }
  dirty = true;
  char buf[96];
  std::snprintf(buf, sizeof(buf), "种子点 @ (%.0f,%.0f)（%s）", x, y,
                shape_layer.c_str());
  SetMessage(buf);
  return true;
}

void DrawnEditor::SetProgressStep(int step) {
  progress = std::clamp(step, 0, 4) * 0.25;
}

}  // namespace tiehuxer::designer::drawn
