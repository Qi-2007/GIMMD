#pragma once
#include "leg_ik.h"
#include "generated/fk_profile.h"
namespace gimmd::root_controls {
namespace vmd=BetterEndfieldNext::Vmd;
// Center orientation is composed into the pelvis. Without source PMX pivots,
// pitch/roll use a pelvis pivot approximation; master/Groove rotation is refused.
inline bool supported(unsigned index,vmd::Quaternion q) {
    return index==1 ? true:
        std::abs(q.x)+std::abs(q.y)+std::abs(q.z)<=0.00001f;
}
// Some baked exports leave the regular root controls neutral and put the
// same translation on both torso siblings. Promote it once, keeping FK rotations.
inline const std::vector<vmd::BoneKey>* baked_torso_translation(const vmd::Motion& motion) {
    const auto upper=motion.bones.find("\x8f\xe3\x94\xbc\x90\x67");
    const auto lower=motion.bones.find("\x89\xba\x94\xbc\x90\x67");
    if(upper==motion.bones.end()||lower==motion.bones.end())return nullptr;
    const auto& keys=lower->second;
    if(keys.size()<2||keys.size()!=upper->second.size())return nullptr;
    for(const auto name:fk_profile::RootTrackNames){
        const auto track=motion.bones.find(name);
        if(track==motion.bones.end())continue;
        for(const auto& k:track->second)
            if(leg_ik::length(k.position)>.0001f||!supported(0,k.rotation))return nullptr;
    }
    const auto waist=motion.bones.find("\x8d\x98");
    if(waist!=motion.bones.end())for(const auto& k:waist->second)
        if(leg_ik::length(leg_ik::sub(k.position,waist->second.front().position))>.0001f||!supported(0,k.rotation))return nullptr;
    bool moving=false;
    for(size_t i=0;i<keys.size();++i){
        const auto& a=keys[i];const auto& b=upper->second[i];
        if(a.frame!=b.frame||leg_ik::length(leg_ik::sub(a.position,b.position))>.0001f)return nullptr;
        for(unsigned j=0;j<16;++j)if(j%4!=3&&a.interpolation[j]!=b.interpolation[j])return nullptr;
        moving|=leg_ik::length(leg_ik::sub(a.position,keys.front().position))>.001f;
    }
    return moving?&keys:nullptr;
}
inline bool sample(const std::vector<vmd::BoneKey> (&tracks)[3],double frame,vmd::Vec3* position,vmd::Quaternion* center) {
    vmd::BoneSample value[3]{};
    for (unsigned i=0;i<3;++i) if (!tracks[i].empty()&&!vmd::SampleBone(tracks[i],frame,value[i])) return false;
    // Master translation + Center translation + Center-rotated child Groove translation.
    *center=value[1].rotation;
    *position=leg_ik::add(leg_ik::add(value[0].position,value[1].position),
        leg_ik::vector(leg_ik::rotation(*center),value[2].position));
    return leg_ik::finite(*position);
}
inline vmd::Quaternion pelvis(vmd::Quaternion center,vmd::Quaternion lower_body) {
    return rotation_preview::multiply(center,lower_body);
}
}
