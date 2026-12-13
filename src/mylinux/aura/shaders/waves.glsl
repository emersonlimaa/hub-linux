vec4 aura(vec2 uv) {
    vec2 p = uv * res;
    vec2 center = ms * res;
    float d = distance(p, center);
    float wave = 0.5 + 0.5 * sin(d * 0.035 - t * 1.8);
    vec3 background = mix(vec3(0.045, 0.05, 0.085), vec3(0.08, 0.065, 0.13), uv.y);
    vec3 glow = vec3(0.42, 0.36, 0.80);
    float k = max(strength, 0.15) * wave * exp(-d * 0.0028);
    return vec4(background + glow * k * 0.55, 1.0);
}
