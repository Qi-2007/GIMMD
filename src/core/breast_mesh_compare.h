#pragma once
#include "body_collision.h"
#include <array>
#include <iomanip>
#include <ostream>
#include <vector>

namespace gimmd::breast_mesh {
namespace bc=body_collision;
constexpr float Perturbation=.01f, Stretched=1.6f;
inline bc::Vec shape_scale(bc::Vec rest,float factor){
    return {rest.x*factor,rest.y*(1.f+(factor-1.f)*.85f),rest.z*factor};
}
struct Pair {
    std::vector<bc::Vec> baseline,stretched;
    std::vector<unsigned> indices;
    std::vector<std::array<float,2>> influence;
    const char* influence_status="not-measured";
    float max_displacement=0;unsigned moved_over_mm=0;
};
// Input vertices have world axes and units, relative to a fixed renderer origin.
// All bakes are synchronous reads of the same renderer. pose(factor,side) always
// sets BOTH bones from rest; side=-1 means no probe translation, 0/1 = left/right.
// The owner restores the exact paused pose before publishing any of these arrays.
template<class Pose,class Bake,class Topology>
bool sample(Pair& p,const std::array<bc::Vec,2>& world_deltas,Pose pose,Bake bake,Topology topology){
    p={};if(!pose(1.f,-1)||!bake(p.baseline)||p.baseline.empty()||!topology(p.indices)||p.indices.empty()||p.indices.size()%3)return false;
    const auto count=p.baseline.size();for(auto i:p.indices)if(i>=count)return false;
    for(auto v:p.baseline)if(!bc::finite(v))return false;
    if(!pose(Stretched,-1)||!bake(p.stretched)||p.stretched.size()!=count)return false;
    std::vector<unsigned> check;if(!topology(check)||check!=p.indices)return false;
    for(size_t i=0;i<count;++i){const float d=bc::length(bc::sub(p.stretched[i],p.baseline[i]));
        if(!std::isfinite(d))return false;p.max_displacement=std::max(p.max_displacement,d);if(d>.001f)++p.moved_over_mm;}
    std::vector<std::array<float,2>> weights(count);std::vector<bc::Vec> moved;
    for(int side=0;side<2;++side){
        const auto d=world_deltas[side];const float length2=bc::dot(d,d);
        p.influence_status="probe-unavailable";
        if(!std::isfinite(length2)||length2<1e-8f||!pose(1.f,side)||!bake(moved)||moved.size()!=count||!topology(check)||check!=p.indices)return true;
        for(size_t i=0;i<count;++i){const auto diff=bc::sub(moved[i],p.baseline[i]);const float w=bc::dot(diff,d)/length2;
            // Reject an unrelated mesh change rather than exporting it as a weight.
            if(!std::isfinite(w)||w<-.025f||w>1.025f||bc::length(bc::sub(diff,bc::scale(d,w)))>.025f*std::sqrt(length2)){
                p.influence_status="nonlinear-response";return true;}
            weights[i][side]=std::clamp(w,0.f,1.f);
        }
    }
    p.influence.swap(weights);p.influence_status="measured";return true;
}
inline void vec(std::ostream& out,bc::Vec p){out<<'['<<p.x<<','<<p.y<<','<<p.z<<']';}
inline void arrays(std::ostream& out,const Pair& p,bc::Vec origin){
    out<<std::setprecision(9)<<",\"space\":\"world-relative-to-origin\",\"origin\":";vec(out,origin);
    out<<",\"projection\":0,\"baselineScale\":1,\"stretchedScale\":1.6,\"vertexCount\":"<<p.baseline.size()
       <<",\"maxDisplacement\":"<<p.max_displacement<<",\"movedOver1mm\":"<<p.moved_over_mm;
    const auto points=[&](const char* name,const auto& data){out<<",\""<<name<<"\":[";
        for(size_t i=0;i<data.size();++i){if(i)out<<',';vec(out,data[i]);}out<<']';};
    points("baselineVertices",p.baseline);points("stretchedVertices",p.stretched);
    out<<",\"indices\":[";for(size_t i=0;i<p.indices.size();++i)out<<(i?",":"")<<p.indices[i];
    out<<"],\"influenceStatus\":\""<<p.influence_status<<"\",\"measuredSubtreeInfluenceLR\":";
    if(p.influence.empty()){out<<"null";return;}
    out<<'[';for(size_t i=0;i<p.influence.size();++i)
        out<<(i?",":"")<<'['<<p.influence[i][0]<<','<<p.influence[i][1]<<']';out<<']';
}
}
