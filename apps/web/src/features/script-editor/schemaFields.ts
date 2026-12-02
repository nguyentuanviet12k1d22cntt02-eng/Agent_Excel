/**
 * Liệt kê mọi trường và loại của lược đồ kịch bản v1 (GĐ7 bước 7.4), để test độ phủ biểu mẫu so với danh sách
 * khai báo trong `formCoverage.ts`. Đường dẫn dạng `steps[].guide[]{action=select_cells}.range`:
 * - `[]` là phần tử mảng, `[0]` là phần tử theo vị trí (`prefixItems`); `{khóa=giá trị}` là một nhánh `oneOf` phân biệt bằng hằng (`type`, `action`, `level`);
 * - điều kiện chấm (`check_*`) chỉ liệt kê tới loại (`{type=…}`), tham số của từng loại đối chiếu riêng với
 *   danh mục tiêu chí của biểu mẫu Red Flag.
 */

type Schema = boolean | { [key: string]: unknown };

/** Lược đồ gốc (JSON đọc từ file): chỉ cần `$defs` và `properties`. */
export interface SchemaRoot {
  $defs: Record<string, unknown>;
  properties?: unknown;
}

type Root = SchemaRoot;

const DISCRIMINATORS = ["type", "action", "level"] as const;

function resolve(root: Root, schema: Schema): { schema: Schema; def?: string } {
  if (typeof schema === "object" && typeof schema.$ref === "string") {
    // "#/$defs/exercise" hoặc trỏ sâu "#/$defs/exercise/properties/skills"
    const def = schema.$ref.replace("#/$defs/", "");
    let target: unknown = root.$defs;
    for (const part of def.split("/")) target = (target as Record<string, unknown> | undefined)?.[part];
    if (target === undefined) throw new Error(`Không có $defs/${def}`);
    return { ...resolve(root, target as Schema), def };
  }
  return { schema };
}

/** Hằng phân biệt của một nhánh oneOf: `type=value_equals`, `action=click|observe`, `level=3`. */
function discriminator(root: Root, branch: Schema): { key: string; label: string } | undefined {
  const { schema } = resolve(root, branch);
  if (typeof schema !== "object") return undefined;
  const properties = (schema.properties ?? {}) as Record<string, Schema>;
  for (const key of DISCRIMINATORS) {
    const prop = properties[key];
    if (typeof prop !== "object") continue;
    if ("const" in prop) return { key, label: `${key}=${String(prop.const)}` };
    if (Array.isArray(prop.enum)) return { key, label: `${key}=${prop.enum.map(String).join("|")}` };
  }
  return undefined;
}

/** Đường dẫn của điều kiện chấm: dừng ở loại. */
const CHECK_DEFS = new Set(["check", "global_check"]);

export function schemaFields(root: Root): string[] {
  const out = new Set<string>();

  function walk(schema: Schema, path: string, stack: string[], skip?: string) {
    const { schema: node, def } = resolve(root, schema);
    if (typeof node !== "object") return;
    if (def && stack.includes(def)) return; // đệ quy (hàm lồng nhau): đã liệt kê ở tầng trên
    const next = def ? [...stack, def] : stack;
    const variants = (node.oneOf ?? node.anyOf) as Schema[] | undefined;
    if (def && CHECK_DEFS.has(def) && variants) {
      for (const branch of variants) {
        const d = discriminator(root, branch);
        if (d) out.add(`${path}{${d.label}}`);
      }
      return;
    }
    for (const part of (node.allOf ?? []) as Schema[]) walk(part, path, next, skip);
    if (variants) {
      for (const branch of variants) {
        const d = discriminator(root, branch);
        if (d) {
          const branchPath = `${path}{${d.label}}`;
          out.add(branchPath);
          walk(branch, branchPath, next, d.key);
        } else {
          walk(branch, path, next, skip);
        }
      }
    }
    for (const [key, prop] of Object.entries((node.properties ?? {}) as Record<string, Schema>)) {
      if (key === skip) continue;
      const fieldPath = path ? `${path}.${key}` : key;
      out.add(fieldPath);
      walk(prop, fieldPath, next);
    }
    // Mảng theo vị trí (4 cấp gợi ý): `[0]`…`[3]`
    ((node.prefixItems ?? []) as Schema[]).forEach((item, i) => walk(item, `${path}[${String(i)}]`, next));
    if (node.items !== undefined) walk(node.items as Schema, `${path}[]`, next);
  }

  walk({ properties: root.properties ?? {} }, "", []);
  return [...out].sort();
}
