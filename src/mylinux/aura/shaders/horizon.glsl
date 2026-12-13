vec4 aura(vec2 uv) {
    vec3 color = mix(vec3(0.025, 0.03, 0.05), vec3(0.055, 0.055, 0.085), uv.y);
    float horizon = 0.56 + (ms.y - 0.5) * 0.06 * strength;
    float glow = exp(-abs(uv.y - horizon) * 22.0);
    color += vec3(0.34, 0.28, 0.62) * glow * 0.55;
    if (uv.y > horizon) {
        float y = uv.y - horizon;
        float z = 0.09 / y;
        float x = (uv.x - 0.5 - (ms.x - 0.5) * 0.12 * strength) * z * 9.0;
        float line_width = 0.012 * z + 0.008;
        float lx = 1.0 - smoothstep(0.0, line_width, abs(fract(x + 0.5) - 0.5));
        float lz = 1.0 - smoothstep(0.0, line_width, abs(fract(z * 1.2 - t * 0.12 + 0.5) - 0.5));
        float fade = exp(-z * 0.18);
        color += vec3(0.36, 0.38, 0.66) * max(lx, lz) * fade * 0.85;
    }
    return vec4(color, 1.0);
}
