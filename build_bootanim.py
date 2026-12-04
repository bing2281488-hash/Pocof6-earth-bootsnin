import math
import zipfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

WIDTH = 1220
HEIGHT = 2712
FPS = 60

PART0_FRAMES = 60
PART1_FRAMES = 180

OUT_DIR = Path("bootanim_build")
ZIP_OUT = Path("bootanimation.zip")


def make_starfield(seed: int = 42, count: int = 450) -> Image.Image:
    rng = np.random.default_rng(seed)
    img = Image.new("RGB", (WIDTH, HEIGHT), (3, 5, 12))
    draw = ImageDraw.Draw(img)

    xs = rng.integers(0, WIDTH, size=count)
    ys = rng.integers(0, HEIGHT, size=count)
    sizes = rng.choice([1, 1, 1, 2, 2, 3], size=count)
    brights = rng.integers(90, 255, size=count)

    for x, y, r, b in zip(xs, ys, sizes, brights):
        tint = int(rng.integers(-15, 20))
        color = (
            max(0, min(255, int(b + tint))),
            max(0, min(255, int(b))),
            max(0, min(255, int(b + abs(tint)))),
        )
        draw.ellipse((int(x) - r, int(y) - r, int(x) + r, int(y) + r), fill=color)

    return img


def make_world_texture(tex_w: int = 1024, tex_h: int = 512) -> np.ndarray:
    y_idx, x_idx = np.mgrid[0:tex_h, 0:tex_w].astype(np.float32)
    lon = (x_idx / tex_w) * 2.0 * math.pi
    lat = ((y_idx / tex_h) - 0.5) * math.pi

    continents = (
        0.55 * np.sin(lon * 2.0 + 0.6) * np.cos(lat * 2.2)
        + 0.35 * np.cos(lon * 3.0 - 1.1) * np.sin(lat * 3.5 + 0.4)
        + 0.25 * np.sin(lon * 5.0 + lat * 4.0)
    )

    clouds = np.clip(
        0.5 + 0.5 * np.sin(lon * 4.0 + lat * 9.0) * np.cos(lat * 6.0 - 0.5),
        0.0,
        1.0,
    )
    cloud_mask = np.clip((clouds - 0.72) * 4.0, 0.0, 1.0) * 0.45

    ocean_r = np.full((tex_h, tex_w), 12.0, dtype=np.float32)
    ocean_g = np.full((tex_h, tex_w), 58.0, dtype=np.float32)
    ocean_b = np.full((tex_h, tex_w), 148.0, dtype=np.float32)

    land_mask = np.clip((continents - 0.08) * 6.0, 0.0, 1.0)
    lat_factor = np.cos(lat)
    land_r = 36.0 + 65.0 * (1.0 - lat_factor) + 25.0 * np.sin(lon * 4.0)
    land_g = 118.0 - 25.0 * (1.0 - lat_factor) + 20.0 * np.cos(lat * 5.0)
    land_b = 48.0 + 15.0 * (1.0 - lat_factor)

    r = ocean_r * (1.0 - land_mask) + land_r * land_mask
    g = ocean_g * (1.0 - land_mask) + land_g * land_mask
    b = ocean_b * (1.0 - land_mask) + land_b * land_mask

    polar = np.clip((np.abs(lat) - 1.18) * 5.0, 0.0, 1.0)
    r = r * (1.0 - polar) + 235.0 * polar
    g = g * (1.0 - polar) + 242.0 * polar
    b = b * (1.0 - polar) + 250.0 * polar

    r = r * (1.0 - cloud_mask) + 245.0 * cloud_mask
    g = g * (1.0 - cloud_mask) + 248.0 * cloud_mask
    b = b * (1.0 - cloud_mask) + 255.0 * cloud_mask

    return np.stack([r, g, b], axis=-1)


def render_earth_frame(
    bg_starfield: Image.Image,
    tex: np.ndarray,
    spin_angle: float,
    alpha: float = 1.0,
) -> Image.Image:
    radius = 430
    cx, cy = WIDTH // 2, HEIGHT // 2 - 60

    yy, xx = np.mgrid[cy - radius - 40 : cy + radius + 40, cx - radius - 40 : cx + radius + 40].astype(np.float32)
    dx = (xx - cx) / radius
    dy = (yy - cy) / radius
    dist2 = dx * dx + dy * dy

    frame = bg_starfield.copy()
    arr = np.array(frame, dtype=np.float32)

    glow = np.exp(-np.maximum(0.0, np.sqrt(dist2) - 0.96) * 14.0) * np.clip(1.4 - np.sqrt(dist2) * 0.4, 0.0, 1.0)
    patch = arr[cy - radius - 40 : cy + radius + 40, cx - radius - 40 : cx + radius + 40]
    patch[:, :, 0] += glow * 35.0
    patch[:, :, 1] += glow * 130.0
    patch[:, :, 2] += glow * 255.0

    inside = dist2 <= 1.0
    if np.any(inside):
        x_in = dx[inside]
        y_in = dy[inside]
        z_in = np.sqrt(np.maximum(0.0, 1.0 - x_in * x_in - y_in * y_in))

        tilt = math.radians(18.0)
        y_rot = y_in * math.cos(tilt) - z_in * math.sin(tilt)
        z_rot = y_in * math.sin(tilt) + z_in * math.cos(tilt)

        lat = np.arcsin(np.clip(y_rot, -1.0, 1.0))
        lon = np.arctan2(x_in, z_rot) + spin_angle

        tex_h, tex_w, _ = tex.shape
        u = ((lon / (2.0 * math.pi)) % 1.0) * (tex_w - 1)
        v = ((lat / math.pi) + 0.5) * (tex_h - 1)

        ui = np.clip(u.astype(np.int32), 0, tex_w - 1)
        vi = np.clip(v.astype(np.int32), 0, tex_h - 1)

        sphere_rgb = tex[vi, ui].copy()

        light_dir = np.array([-0.65, -0.45, 0.61], dtype=np.float32)
        light_dir /= np.linalg.norm(light_dir)
        normals = np.stack([x_in, y_in, z_in], axis=-1)
        ndotl = np.sum(normals * light_dir, axis=-1)
        shade = np.clip((ndotl + 0.28) / 1.28, 0.14, 1.15)[..., None]

        rim = np.power(1.0 - z_in, 3.0)[..., None]
        sphere_rgb = sphere_rgb * shade + rim * np.array([40.0, 145.0, 255.0], dtype=np.float32)

        patch[inside] = sphere_rgb

    arr[cy - radius - 40 : cy + radius + 40, cx - radius - 40 : cx + radius + 40] = np.clip(patch, 0, 255)
    result = Image.fromarray(arr.astype(np.uint8), mode="RGB")

    draw = ImageDraw.Draw(result)
    draw.text((WIDTH // 2 - 28, HEIGHT - 280), "POCO F6", fill=(140, 185, 255))

    if alpha < 1.0:
        black = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
        result = Image.blend(black, result, max(0.0, min(1.0, alpha)))

    return result


def build_zip(src_dir: Path, zip_path: Path) -> None:
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.write(src_dir / "desc.txt", arcname="desc.txt")
        for part in ("part0", "part1"):
            part_dir = src_dir / part
            for png in sorted(part_dir.glob("*.png")):
                zf.write(png, arcname=f"{part}/{png.name}")


def main() -> None:
    (OUT_DIR / "part0").mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "part1").mkdir(parents=True, exist_ok=True)

    desc_text = (
        f"{WIDTH} {HEIGHT} {FPS}\n"
        f"c 1 0 part0\n"
        f"c 0 0 part1\n"
    )
    (OUT_DIR / "desc.txt").write_text(desc_text, encoding="utf-8")

    stars = make_starfield()
    tex = make_world_texture()

    for i in range(PART0_FRAMES):
        t = i / PART0_FRAMES
        angle = t * (2.0 * math.pi / PART1_FRAMES) * PART0_FRAMES
        img = render_earth_frame(stars, tex, spin_angle=angle, alpha=t)
        img.save(OUT_DIR / "part0" / f"frame_{i:04d}.png", optimize=True)

    for i in range(PART1_FRAMES):
        angle = (i / PART1_FRAMES) * 2.0 * math.pi
        img = render_earth_frame(stars, tex, spin_angle=angle, alpha=1.0)
        img.save(OUT_DIR / "part1" / f"frame_{i:04d}.png", optimize=True)

    build_zip(OUT_DIR, ZIP_OUT)
    print(f"Готово! Сгенерирован {ZIP_OUT.resolve()}")


if __name__ == "__main__":
    main()
  
