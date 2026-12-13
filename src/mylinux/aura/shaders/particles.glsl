float particles_hash(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}
vec4 aura(vec2 uv) {
    vec2 aspect = vec2(res.x / res.y, 1.0);
    vec2 p = uv * aspect;
    vec2 mouse = ms * aspect;
    vec2 away = p - mouse;
    float closeness = exp(-length(away) * 7.0);
    p += normalize(away + 1e-4) * closeness * 0.06 * strength;
    vec3 color = mix(vec3(0.035, 0.04, 0.07), vec3(0.06, 0.05, 0.10), uv.y);
    float total = 0.0;
    for (int c = 0; c < 3; c++) {
        float fc = float(c);
        float density = 10.0 + fc * 9.0;
        vec2 q = p * density + vec2(fc * 13.0, t * (0.10 + fc * 0.06));
        vec2 id = floor(q);
        vec2 f = fract(q) - 0.5;
        float r = particles_hash(id + fc * 7.0);
        vec2 center = vec2(r - 0.5, fract(r * 13.7) - 0.5) * 0.6;
        float d = length(f - center);
        float twinkle = 0.55 + 0.45 * sin(t * (0.6 + r) + r * 6.2831);
        total += smoothstep(0.11, 0.0, d) * (0.35 + 0.65 * r) * twinkle * (1.0 - fc * 0.25);
        total += exp(-d * 18.0) * 0.18 * r;
    }
    color += vec3(0.62, 0.58, 0.88) * total * 0.75;
    return vec4(color, 1.0);
}
