#pragma once
#include "physics_controls.h"
#include "secondary_physics.h"
#include "skinned_cloth.h"

namespace gimmd::breast_physics {
namespace bc=body_collision;
namespace skin=skinned_cloth;
struct OrnamentWeight {
    float before=0;bool dirty=false;
    template<class Read,class Write> bool update(float scale,bool restoring,Read read_weight,Write write_weight){
        if(!std::isfinite(scale))return false;
        const float t=restoring?0.f:std::clamp((scale-1.f)/.6f,0.f,1.f);
        const float target=before+(100.f-before)*t;
        float actual=read_weight();if(!std::isfinite(actual))return false;
        if(std::abs(actual-target)>.001f){
            dirty=true;write_weight(target);actual=read_weight();
            if(!std::isfinite(actual)||std::abs(actual-target)>.01f)return false;
        }
        if(restoring)dirty=false;return true;
    }
};
struct Spring {
    bc::Vec offset{},velocity{}; // Both are expressed in the bone parent's frame.
    static constexpr float dt=float(secondary_physics::Clock::Step);

    void limit(){
        const auto axis=[](float& p,float& v,float lo,float hi){
            p=std::clamp(p,lo,hi);
            if((p==lo&&v<0)||(p==hi&&v>0))v=0;
        };
        axis(offset.x,velocity.x,-.035f,.035f);
        axis(offset.y,velocity.y,-.045f,.035f);
        axis(offset.z,velocity.z,-.015f,.045f);
    }
    void advance(const physics_controls::Settings& settings,bc::Vec local_spine_velocity){
        const float scale=settings.breast_scale;
        auto force=bc::add(bc::scale(offset,-140.f*settings.breast_stiffness),
                           bc::scale(velocity,-12.f*settings.breast_damping));
        force=bc::add(force,bc::scale(local_spine_velocity,-.18f*scale));
        force.y-=.015f*(scale-1.f);
        velocity=bc::add(velocity,bc::scale(force,dt/(scale*scale)));
        offset=bc::add(offset,bc::scale(velocity,dt));
        limit();
    }
    bool contact_arm(const skin::Frame& parent,bc::Vec base,const bc::Capsule& arm,float radius){
        // Test this substep's pose, including projection and any preceding arm contact.
        const auto world=skin::point(parent,bc::add(base,offset));
        auto point=world,previous=bc::sub(world,skin::vector(parent,bc::scale(velocity,dt)));
        if(!bc::project(arm,arm.radius+radius,point,previous,parent.axis[2]))return true;
        bc::Vec push{},next_velocity{};
        if(!skin::inverse_vector(parent,bc::sub(point,world),push)||
           !skin::inverse_vector(parent,bc::scale(bc::sub(point,previous),1.f/dt),next_velocity))return false;
        offset=bc::add(offset,push);velocity=next_velocity;
        limit();return true;
    }
};
}
