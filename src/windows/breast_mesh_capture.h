#pragma once
// Included in secondary_physics. This optional diagnostic runs synchronously at
// a held pose, without advancing the clock or touching the shared renderer mesh.
namespace breast_capture {
namespace mesh=gimmd::breast_mesh;
struct Side {void* bone=nullptr;const BreastBone* binding=nullptr;position::Vec scale{},local{};Quat rotation{};};
struct Rig {Side sides[2]{};std::array<contact::Vec,2> deltas{},centers{};skin::Frame renderer_frame{};};
static bool sample(void* renderer,void* copy,const Rig& rig,mesh::Pair& data){
    const auto pose=[&](float factor,int perturb){
        for(int i=0;i<2;++i){const auto& side=rig.sides[i];const auto& b=*side.binding;
            const auto scale=mesh::shape_scale({b.rest_scale.x,b.rest_scale.y,b.rest_scale.z},factor);
            auto local=b.rest_local;if(i==perturb)local.x+=mesh::Perturbation;
            if(!put_breast_pose(side.bone,{scale.x,scale.y,scale.z},local,b.rest_rotation))return false;
        }return true;
    };
    const auto bake=[&](std::vector<contact::Vec>& points){
        if(!skin_proxy::bake_local(renderer,copy,points))return false;
        // Apply only the linear part: do not subtract two large world positions to measure 1 cm.
        for(auto& p:points)p=skin::vector(rig.renderer_frame,p);return true;
    };
    return mesh::sample(data,rig.deltas,pose,bake,[&](auto& indices){return skin_proxy::triangle_indices(copy,indices);});
}
static bool restore_paused(const Side& side){
    position::Vec v{};Quat q{};bool ok=position::write_scale(side.bone,side.scale,&v);
    ok=position::write(side.bone,side.local,&v)&&ok;
    return motion::write_local(side.bone,&side.rotation,&q)&&ok;
}
static bool guarded(void* renderer,void* source,const Rig& rig,mesh::Pair& data,bool& restored){
    const auto clone_mesh=reinterpret_cast<GetTransformFn>(entry("DiagnosticMeshClone",resource_base));
    if(!clone_mesh)return false;void* copy=nullptr;bool owned=false,touched=false,ok=false;
    __try {
        __try {
            copy=clone_mesh(source);owned=copy&&identity(copy)&&identity(copy)!=identity(source);
            if(owned){touched=true;restored=false;ok=sample(renderer,copy,rig,data);}
        }__finally {
            if(touched){const bool left=restore_paused(rig.sides[0]);const bool right=restore_paused(rig.sides[1]);restored=left&&right;}
            if(owned)destroy(copy,false);
        }
    }__except(EXCEPTION_EXECUTE_HANDLER){ok=false;}
    return ok&&restored;
}
static void* body_renderer(void* model){
    if(!collect(model))return nullptr;void* found=nullptr;
    for(unsigned i=0;i<tree_count;++i){if(std::wcscmp(tree[i].name,L"Body"))continue;
        void* items[64]{};unsigned count=0;if(!components(hierarchy::component_game_object(tree[i].transform),items,count))return nullptr;
        for(unsigned k=0;k<count;++k){char name[96]{};if(!class_name(items[k],name)||std::strcmp(name,"SkinnedMeshRenderer"))continue;
            if(found)return nullptr;found=items[k];}
    }return found;
}
// A refused/failed diagnostic does not stop playback unless the paused pose could not be restored.
static bool capture(void* model,void* (&bones)[2],void* (&parents)[2],double seconds){
    if(s.breast_count!=2||s.breasts[0].is_left==s.breasts[1].is_left){s.breast_capture_status="requires-both-bones";return true;}
    const auto path=gimmd::player_session::directory/L"breast-mesh-compare.json";std::error_code ec;
    if(std::filesystem::exists(path,ec)){s.breast_capture_status="already-captured";return true;}
    void* renderer=body_renderer(model);void* source=renderer?mesh_get(renderer):nullptr;Rig rig{};
    if(!identity(source)||!skin_proxy::frame(renderer,rig.renderer_frame,true)){s.breast_capture_status="body-renderer-unavailable";return true;}
    for(unsigned i=0;i<2;++i){auto& b=s.breasts[i];const unsigned k=b.is_left?0:1;auto& side=rig.sides[k];side.bone=bones[i];side.binding=&b;
        skin::Frame parent_frame{};if(!position::read(position::get_scale,side.bone,&side.scale)||!position::read(position::get,side.bone,&side.local)||
           !motion::read_local(side.bone,&side.rotation)||!skin_proxy::frame(parents[i],parent_frame)){s.breast_capture_status="paused-pose-unavailable";return true;}
        rig.deltas[k]=skin::vector(parent_frame,{mesh::Perturbation,0,0});
        const auto rest=b.rest_local;
        rig.centers[k]=contact::add(contact::sub(parent_frame.position,rig.renderer_frame.position),skin::vector(parent_frame,{rest.x,rest.y,rest.z}));
    }
    bool restored=true;mesh::Pair data;
    if(!guarded(renderer,source,rig,data,restored)){s.breast_capture_status=restored?"sampling-failed":"restore-failed";return restored;}
    const auto tmp=gimmd::player_session::directory/L"breast-mesh-compare.tmp";
    std::ofstream out(tmp,std::ios::trunc);out<<"{\"schemaVersion\":1,\"renderer\":\"Body\",\"model\":";
    hierarchy::json_string(out,s.paths[0].name);out<<",\"seconds\":"<<std::setprecision(12)<<seconds<<",\"bonesLR\":[";
    hierarchy::json_string(out,s.paths[rig.sides[0].binding->path].name);out<<',';hierarchy::json_string(out,s.paths[rig.sides[1].binding->path].name);out<<']';
    out<<",\"breastCentersLR\":[";mesh::vec(out,rig.centers[0]);out<<',';mesh::vec(out,rig.centers[1]);out<<']';
    mesh::arrays(out,data,rig.renderer_frame.position);out<<"}\n";out.close();
    if(out){std::filesystem::rename(tmp,path,ec);if(!ec){s.breast_capture_status=data.influence.empty()?"captured-geometry-only":"captured";return true;}}
    std::filesystem::remove(tmp,ec);s.breast_capture_status="write-failed";return true;
}
}
