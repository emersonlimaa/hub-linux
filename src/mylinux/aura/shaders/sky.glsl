float sky_hash(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}
float sky_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(mix(sky_hash(i), sky_hash(i + vec2(1.0, 0.0)), u.x),
               mix(sky_hash(i + vec2(0.0, 1.0)), sky_hash(i + vec2(1.0, 1.0)), u.x), u.y);
}
float sky_cloud(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 5; i++) {
        v += a * sky_noise(p);
        p *= 2.0;
        a *= 0.5;
    }
    return v;
}
vec4 aura(vec2 uv) {
    float sun_height = -cos(day * 6.2831853);
    float daylight = smoothstep(-0.22, 0.35, sun_height);
    float horizon = exp(-abs(sun_height) * 5.0);
    vec3 upper = mix(vec3(0.020, 0.030, 0.075), vec3(0.18, 0.34, 0.58), daylight);
    vec3 lower = mix(vec3(0.060, 0.075, 0.140), vec3(0.55, 0.66, 0.78), daylight);
    lower = mix(lower, vec3(0.78, 0.42, 0.26), horizon * 0.55);
    vec3 color = mix(upper, lower, uv.y);
    vec2 q = vec2(uv.x * res.x / res.y, uv.y) * 2.6 + vec2(t * 0.008 + (ms.x - 0.5) * 0.15 * strength, 0.0);
    float cover = smoothstep(0.52, 0.86, sky_cloud(q));
    vec3 cloud = mix(vec3(0.10, 0.11, 0.16), vec3(0.92, 0.92, 0.94), daylight);
    cloud = mix(cloud, vec3(0.85, 0.55, 0.42), horizon * 0.5);
    color = mix(color, cloud, cover * 0.45 * (1.0 - uv.y * 0.6));
    float star = step(0.9965, sky_hash(floor(uv * res / 2.0))) * (1.0 - daylight) * (1.0 - uv.y * 0.7);
    float twinkle = 0.55 + 0.45 * sin(t * 1.5 + sky_hash(floor(uv * res / 2.0) + 3.0) * 6.2831);
    color += vec3(0.85, 0.88, 1.0) * star * twinkle;
    return vec4(color, 1.0);
}
