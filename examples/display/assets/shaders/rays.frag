// Rays turning around the middle of their box, behind the hurry-up: GLSL, written as
// Shadertoy's shaders are. vukery gives it iTime (seconds since its scene showed) and
// iResolution (its box, in pixels); `rays` and `color` come from the Shader's values.

uniform float rays = 12.0;                 // a default, for when values leaves it out
uniform vec3 color = vec3(1.0, 0.4, 0.0);

void mainImage(out vec4 fragColor, in vec2 fragCoord) {
    vec2 centered = (fragCoord - 0.5 * iResolution.xy) / iResolution.y;
    float angle = atan(centered.y, centered.x) + iTime * 0.5;
    float ray = smoothstep(0.0, 0.2, sin(angle * rays));
    float fade = 1.0 - smoothstep(0.1, 0.9, length(centered));

    fragColor = vec4(color, ray * fade * 0.6);     // alpha: how solid, over what's under it
}
