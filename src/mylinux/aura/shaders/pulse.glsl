float pulse_hash(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}
vec4 aura(vec2 uv) {
    vec2 aspect = vec2(res.x / res.y, 1.0);
    vec2 p = (uv - 0.5) * aspect;
    vec2 c = (ms - 0.5) * aspect * 0.25 * strength;
    float d = length(p - c);
    float bass = sound.x;
    float mids = sound.y;
    float treble = sound.z;
    float radius = 0.17 + bass * 0.10;
    float ring = exp(-abs(d - radius) * (38.0 - bass * 16.0));
    float ripples = 0.5 + 0.5 * sin(d * 28.0 - t * 1.6 - bass * 5.0);
    vec3 background = mix(vec3(0.03, 0.03, 0.05), vec3(0.055, 0.045, 0.085), uv.y);
    vec3 tone = mix(vec3(0.34, 0.30, 0.74), vec3(0.70, 0.38, 0.44), clamp(mids * 1.4, 0.0, 1.0));
    vec3 color = background + tone * ring * (0.30 + bass * 0.9);
    color += tone * ripples * exp(-d * 3.5) * 0.06 * (0.3 + sound.w);
    color += vec3(0.8) * treble * 0.25 * step(0.9975, pulse_hash(floor(uv * res / 3.0) + floor(t * 6.0)));
    return vec4(color, 1.0);
}
