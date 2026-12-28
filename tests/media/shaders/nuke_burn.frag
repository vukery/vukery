// Fallout's nuke background (shaders/nuke_burn.gdshader), ported from Godot as the scenes page
// says: UV is fragCoord / iResolution.xy with its y flipped, TEXTURE is iChannel0 (read with y
// flipped back), TIME is iTime, COLOR is fragColor, and the node's modulate is the actor's
// opacity (vukery multiplies it in).

uniform vec2 focus = vec2(0.5, 0.5);
uniform float zoom_depth = 0.05;
uniform float zoom_period = 40.0;
uniform float rumble = 0.0008;
uniform float churn = 0.006;
uniform float glow = 0.35;
uniform float shimmer = 0.0015;

float hash(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x),
               mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x), u.y);
}

float fbm(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
        v += a * noise(p);
        p = p * 2.03 + vec2(1.7, 9.2);
        a *= 0.5;
    }
    return v;
}

float fire_mask(vec3 c) {
    float bright = smoothstep(0.35, 0.85, max(c.r, c.g));
    float warm = smoothstep(0.05, 0.35, c.r - c.b);
    return bright * warm;
}

// Godot's TEXTURE at a Godot UV (y down)
vec3 picture(vec2 uv) {
    return texture(iChannel0, vec2(uv.x, 1.0 - uv.y)).rgb;
}

void mainImage(out vec4 fragColor, in vec2 fragCoord) {
    float t = iTime;
    vec2 UV = fragCoord / iResolution.xy;
    UV.y = 1.0 - UV.y;
    vec2 uv = UV;

    float z = 1.0 + zoom_depth * (0.5 - 0.5 * cos(t * 6.2831853 / zoom_period));
    uv = focus + (uv - focus) / z;

    uv += rumble * vec2(sin(t * 23.0) + 0.6 * sin(t * 37.0 + 1.3),
                        cos(t * 19.0) + 0.6 * sin(t * 41.0 + 0.7));

    float cloud_zone = 1.0 - smoothstep(0.45, 0.62, UV.y);
    vec2 q = uv * vec2(6.0, 4.0) + vec2(0.0, t * 0.08);
    vec2 warp = vec2(fbm(q + t * 0.05), fbm(q + vec2(5.2, 1.3) - t * 0.04)) - 0.5;
    uv += warp * churn * cloud_zone;

    vec3 base = picture(uv);
    float fire = fire_mask(base);
    float wave = sin(uv.y * 260.0 + t * 7.0 + noise(uv * 40.0 + t) * 4.0);
    uv.x += wave * shimmer * fire;
    vec3 col = picture(uv);
    fire = fire_mask(col);

    float swell = 0.5 + 0.5 * sin(t * 1.3);
    float crackle = noise(uv * vec2(60.0, 30.0) + vec2(0.0, -t * 2.5));
    float f = fire * (0.55 * swell + 0.45 * crackle);
    col *= 1.0 + glow * f;
    col += vec3(0.25, 0.08, 0.0) * glow * f * f;

    fragColor = vec4(min(col, vec3(1.0)), 1.0);
}
