vec4 aura(vec2 uv) {
    vec2 shift = (ms - 0.5) * 0.035 * strength;
    vec2 base = 0.5 + (uv - 0.5) * 0.96;
    float d = texture2D(cogl_sampler0, base).a * 2.0 - 1.0;
    vec4 s = texture2D(cogl_sampler0, base - shift * (d - 0.5));
    return vec4(s.rgb / max(s.a, 0.001), 1.0);
}
