#pragma once
// Optional, exclusively named corrective on an authored copy of Barbara's Body.
// A stock Body has no such channel. Never substitute a face morph or move a body bone.
static void bind_ornament_shape(){
    auto& o=s.ornament;
    if(s.breast_count!=2||std::wcscmp(s.paths[0].name,L"Avatar_Girl_Catalyst_Barbara"))return;
    if(s.breast_capture_pending){o.status="raw-capture";return;}
    if(s.settings.breast_scale<=1.f||s.settings.breast_projection!=0){o.status="outside-calibration";return;}
    auto total_shapes=reinterpret_cast<face_motion::Count>(entry("MeshBlendShapeCount",resource_base));
    auto shape_label=reinterpret_cast<face_motion::Name>(entry("MeshBlendShapeName",resource_base));
    o.get=reinterpret_cast<face_motion::Get>(entry("RendererBlendShapeGet",resource_base));
    o.set=reinterpret_cast<face_motion::Set>(entry("RendererBlendShapeSet",resource_base));
    if(!total_shapes||!shape_label||!o.get||!o.set){o.status="renderer-unavailable";return;}
    o.status="no-authored-shape";bool seen_body=false;
    for(unsigned i=0;i<tree_count;++i){if(tree[i].parent!=0||std::wcscmp(tree[i].name,L"Body"))continue;
        void* owner=hierarchy::component_game_object(tree[i].transform);void* items[64]{};unsigned n=0;
        if(!components(owner,items,n)){o.index=-1;o.status="body-unavailable";return;}
        for(unsigned j=0;j<n;++j){char type[96]{};if(!class_name(items[j],type)||std::strcmp(type,"SkinnedMeshRenderer"))continue;
            if(seen_body){o.index=-1;o.status="ambiguous-body";return;}seen_body=true;
            void* asset=mesh_get(items[j]);if(!identity(asset))return;
            const int total=total_shapes(asset);if(total<0||total>512)return;
            for(int k=0;k<total;++k){wchar_t label[96]{};
                if(!hierarchy::string_read(shape_label(asset,k),label)){o.index=-1;o.status="unreadable-shape";return;}
                if(std::wcscmp(label,L"GIMMD_Barbara_OrnamentMount_160"))continue;
                if(o.index>=0){o.index=-1;o.status="ambiguous-shape";return;}
                const float before=o.get(items[j],k);if(!std::isfinite(before)||before<0||before>100){o.status="invalid-weight";return;}
                o.component={identity(items[j]),identity(owner),i};o.mesh=identity(asset);o.index=k;o.weight.before=before;o.status="bound";
            }
        }
    }
}
static bool update_ornament_shape(void* model,float factor,bool restoring){
    auto& o=s.ornament;if(o.index<0||(restoring&&!o.weight.dirty))return true;
    void* cache[768]{};void* renderer=resolve_component(o.component,model,cache);
    if(!renderer||identity(mesh_get(renderer))!=o.mesh){o.status="body-changed";return false;}
    const bool ok=o.weight.update(factor,restoring,[&](){return o.get(renderer,o.index);},[&](float v){o.set(renderer,o.index,v);});
    o.status=ok?(restoring?"restored":factor>1.f?"applied":"neutral"):"readback-failed";return ok;
}
