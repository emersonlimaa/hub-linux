float aurora_hash(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}
float aurora_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(mix(aurora_hash(i), aurora_hash(i + vec2(1.0, 0.0)), u.x),
               mix(aurora_hash(i + vec2(0.0, 1.0)), aurora_hash(i + vec2(1.0, 1.0)), u.x), u.y);
}
vec4 aura(vec2 uv) {
    float aspect = res.x / res.y;
    vec2 q = vec2(uv.x * aspect + (ms.x - 0.5) * 0.25 * strength, uv.y);
    float phase = t * 0.04;
    vec3 color = mix(vec3(0.015, 0.02, 0.045), vec3(0.035, 0.05, 0.08), uv.y);
    for (int i = 0; i < 3; i++) {
        float fi = float(i);
        float band = aurora_noise(vec2(q.x * 1.6 + fi * 3.1, phase * 3.0 + fi));
        float y = 0.22 + 0.14 * fi + 0.09 * sin(q.x * 1.7 + phase * 5.0 + fi * 1.3) + 0.07 * band;
        float glow = exp(-abs(uv.y - y) * (14.0 + fi * 4.0)) * (0.55 + 0.45 * band);
        vec3 tone = mix(vec3(0.12, 0.50, 0.42), vec3(0.32, 0.28, 0.66), fi * 0.5);
        color += tone * glow * 0.32;
    }
    float star = step(0.9978, aurora_hash(floor(uv * res / 2.0)));
    color += vec3(star) * 0.45 * (1.0 - uv.y) * (0.6 + 0.4 * sin(t * 2.0 + uv.x * 40.0));
    return vec4(color, 1.0);
}
