#pragma once
#include <cmath>
#include <istream>
#include <string>
namespace gimmd::physics_controls {
struct Settings {
    bool skirt_arm_collision=true;
    float front_angle=24,rear_angle=10,front_padding_cm=1.5f,rear_padding_cm=.4f;
    float front_response_ms=60,rear_response_ms=160,support_percent=95;
    float breast_scale=1.0f,breast_projection=0.0f,breast_stiffness=0.55f,breast_damping=0.45f;
};
inline bool skirt_capsule_enabled(const Settings& settings,unsigned capsule) {
    // 2..5 are the two upper arms and the two forearms ending at the wrists.
    return settings.skirt_arm_collision||capsule<2||capsule>5;
}
inline bool valid(const Settings& s) {
    const float values[]={s.front_angle,s.rear_angle,s.front_padding_cm,s.rear_padding_cm,s.front_response_ms,s.rear_response_ms,s.support_percent,
        s.breast_scale,s.breast_projection,s.breast_stiffness,s.breast_damping};
    for(float v:values)if(!std::isfinite(v))return false;
    return s.front_angle>=0&&s.front_angle<=180&&s.rear_angle>=0&&s.rear_angle<=180&&
        s.front_padding_cm>=0&&s.front_padding_cm<=5&&s.rear_padding_cm>=0&&s.rear_padding_cm<=5&&
        s.front_response_ms>=20&&s.front_response_ms<=1000&&s.rear_response_ms>=20&&s.rear_response_ms<=1000&&
        s.support_percent>=0&&s.support_percent<=100&&
        s.breast_scale>=0.7f&&s.breast_scale<=1.6f&&s.breast_projection>=-0.05f&&s.breast_projection<=0.08f&&
        s.breast_stiffness>=0.0f&&s.breast_stiffness<=1.0f&&s.breast_damping>=0.0f&&s.breast_damping<=1.0f;
}
inline bool read(std::istream& in,Settings& output) {
    Settings next;std::string version,extra;
    if(!(in>>version)||(version!="GIMMD_PHYSICS_V1"&&version!="GIMMD_PHYSICS_V2"&&version!="GIMMD_PHYSICS_V3")||
        !(in>>next.front_angle>>next.rear_angle>>next.front_padding_cm>>next.rear_padding_cm>>next.front_response_ms>>next.rear_response_ms>>next.support_percent)||
        !valid(next))return false;
    if(version=="GIMMD_PHYSICS_V2"&&!(in>>next.skirt_arm_collision))return false;
    if(version=="GIMMD_PHYSICS_V3"&&(!(in>>next.skirt_arm_collision>>next.breast_scale>>next.breast_projection>>next.breast_stiffness>>next.breast_damping)||!valid(next)))return false;
    if(in>>extra)return false;
    output=next;return true;
}
}
