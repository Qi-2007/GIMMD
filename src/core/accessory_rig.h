#pragma once
#include <string_view>

namespace gimmd::accessory_rig {
enum class Kind { None, Cape, Bag };

inline Kind kind(std::wstring_view name) {
    if(name.starts_with(L"+"))name.remove_prefix(1);
    const auto token=name.substr(0,name.find(L' '));
    if(token==L"AmiceB"||token==L"AmiceF"||token==L"AmiceS")return Kind::Cape;
    if(token==L"LegBagS")return Kind::Bag;
    return Kind::None;
}

inline bool attachment(std::wstring_view name,Kind type) {
    if(name==L"Bip001 Spine"||name==L"Bip001 Spine1"||name==L"Bip001 Spine2")return true;
    if(type==Kind::Cape)return name==L"Bip001 L Clavicle"||name==L"Bip001 R Clavicle";
    return name==L"Bip001 Pelvis"||name==L"Bip001 L Thigh"||name==L"Bip001 R Thigh";
}

// Paths and native particles are both parent-first. Mark only descendants
// of a garment attached to the torso/hip, never an unrelated native branch.
// An undriven mount is eligible only if its entire branch has one child.
struct Roots {unsigned capes=0,bags=0,unowned_chains=0;};
template<class Path,class Particle>
inline Roots classify(const Path* paths,unsigned path_count,Particle* particles,unsigned count,int* mount_child) {
    Roots roots{};
    for(unsigned i=0;i<path_count;++i)mount_child[i]=-1;
    const auto owned=[&](unsigned path){
        for(unsigned i=0;i<count;++i)if(particles[i].real&&particles[i].path==path)return true;
        return false;
    };
    const auto only_child=[&](unsigned path){
        int child=-1;
        for(unsigned i=path+1;i<path_count;++i)if(paths[i].parent_node==int(path)){
            if(child>=0)return -2;
            child=int(i);
        }
        return child;
    };
    for(unsigned i=0;i<count;++i){
        auto& p=particles[i];
        const Kind type=p.real?kind(paths[p.path].name):Kind::None;
        if(p.parent_global>=0){
            const auto& parent=particles[p.parent_global];
            if(parent.drape_depth&&(!p.real||(type==(parent.cape?Kind::Cape:Kind::Bag)&&paths[p.path].parent_node==int(parent.path)))){
                p.drape_depth=parent.drape_depth+1;p.cape=parent.cape;
            }
            continue;
        }
        if(type==Kind::None)continue;
        int anchor=paths[p.path].parent_node;
        while(anchor>=0&&kind(paths[anchor].name)==type)anchor=paths[anchor].parent_node;
        if(anchor<0||!attachment(paths[anchor].name,type))continue;
        bool has_tip=false;
        for(unsigned j=i+1;j<count;++j)if(particles[j].parent_global==int(i)){
            const auto& child=particles[j];
            if(!child.real||(kind(paths[child.path].name)==type&&paths[child.path].parent_node==int(p.path)))has_tip=true;
        }
        if(!has_tip)continue;
        p.drape_depth=1;p.cape=type==Kind::Cape;
        if(p.cape)++roots.capes;else ++roots.bags;
        unsigned child=p.path;
        for(int mount=paths[child].parent_node;mount!=anchor;mount=paths[child].parent_node){
            if(owned(unsigned(mount))||only_child(unsigned(mount))!=int(child))break;
            mount_child[mount]=int(child);child=unsigned(mount);
        }
    }
    // Short front flaps and belt ornaments sometimes have a lever but no
    // native particles. Admit the entire strip together or leave it alone.
    for(unsigned i=0;i<path_count;++i){
        const Kind type=kind(paths[i].name);
        const int parent=paths[i].parent_node;
        if(type==Kind::None||parent<0||!attachment(paths[parent].name,type))continue;
        unsigned chain[4]{},length=0;
        int node=int(i);
        while(node>=0&&length<4&&kind(paths[node].name)==type&&!owned(unsigned(node))){
            chain[length++]=unsigned(node);node=only_child(unsigned(node));
        }
        if(node!=-1||length<2)continue;
        for(unsigned j=1;j<length;++j)mount_child[chain[j-1]]=int(chain[j]);
        ++roots.unowned_chains;
    }
    return roots;
}
}
