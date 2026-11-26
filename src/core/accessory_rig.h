#pragma once
#include <string_view>

namespace gimmd::accessory_rig {
enum class Kind { None, Cape, Bag, HeadOrnament };
enum class EarLink { None, FixedBase, FlexibleTip };

// Amber's A01 is sewn to the headband. DynamicBone aims a parent
// from its child point, so A02 controls A01, and the endpoint controls A02.
template<class Path,class Particle>
inline bool mark_amber_ears(std::wstring_view model,const Path* paths,Particle* particles,unsigned count) {
    if(model!=L"Avatar_Girl_Bow_Ambor"&&model!=L"Avatar_Girl_Bow_AmborCostumeWic")return false;
    bool found=false;
    for(unsigned i=0;i<count;++i){
        auto& tip=particles[i];
        if(tip.real||!tip.head_ornament||tip.parent_global<0)continue;
        auto& middle=particles[tip.parent_global];
        if(!middle.real||middle.parent_global<0)continue;
        const auto& root=particles[middle.parent_global];
        if(!root.real||root.parent_global>=0)continue;
        const auto& base=paths[root.path];
        if(base.parent_node<0||std::wstring_view(paths[base.parent_node].name)!=L"Bip001 Head")continue;
        const std::wstring_view first=base.name,second=paths[middle.path].name;
        if((first==L"+EarS L A01"&&second==L"+EarS L A02")||(first==L"+EarS R A01"&&second==L"+EarS R A02")){
            middle.ear_link=EarLink::FixedBase;tip.ear_link=EarLink::FlexibleTip;found=true;
        }
    }
    return found;
}

inline Kind kind(std::wstring_view name) {
    if(name.starts_with(L"+"))name.remove_prefix(1);
    const auto token=name.substr(0,name.find(L' '));
    if(token==L"AmiceB"||token==L"AmiceF"||token==L"AmiceS")return Kind::Cape;
    if(token==L"LegBagS")return Kind::Bag;
    if(token==L"EarS"||token==L"EardropS"||token==L"HatU"||token==L"PendantS")return Kind::HeadOrnament;
    return Kind::None;
}

inline bool attachment(std::wstring_view name,Kind type) {
    if(type==Kind::HeadOrnament)return name==L"Bip001 Head";
    if(name==L"Bip001 Spine"||name==L"Bip001 Spine1"||name==L"Bip001 Spine2")return true;
    if(type==Kind::Cape)return name==L"Bip001 L Clavicle"||name==L"Bip001 R Clavicle";
    return name==L"Bip001 Pelvis"||name==L"Bip001 L Thigh"||name==L"Bip001 R Thigh";
}

inline bool same_chain(std::wstring_view a,std::wstring_view b,Kind type) {
    if(kind(b)!=type)return false;
    if(type!=Kind::HeadOrnament)return true;
    // Keep an earring or a second ornament sharing a mounting point independent.
    if(a.starts_with(L"+"))a.remove_prefix(1);
    if(b.starts_with(L"+"))b.remove_prefix(1);
    const auto end_a=a.find_last_not_of(L"0123456789")+1,end_b=b.find_last_not_of(L"0123456789")+1;
    return end_a<a.size()&&end_b<b.size()&&a.substr(0,end_a)==b.substr(0,end_b);
}

// Paths and native particles are both parent-first. Mark only descendants
// of a garment attached to the torso/hip, never an unrelated native branch.
// An undriven mount is eligible only if its entire branch has one child.
struct Roots {unsigned capes=0,bags=0,head_ornaments=0,unowned_chains=0;};
template<class Path,class Particle>
inline Roots classify(const Path* paths,unsigned path_count,Particle* particles,unsigned count,int* mount_child,bool head_only=false) {
    Roots roots{};
    for(unsigned i=0;i<path_count;++i)mount_child[i]=-1;
    const auto eligible_anchor=[&](int anchor,Kind type){
        if(anchor<0)return false;
        if(attachment(paths[anchor].name,type))return true;
        // Amber's waist helper is a sibling of the pelvis under Bip001.
        // It anchors the pouch, but must never be driven by its spring.
        if(type!=Kind::Bag||std::wstring_view(paths[anchor].name)!=L"+PelvisTwist CF A01")return false;
        const int parent=paths[anchor].parent_node;
        return parent>=0&&(std::wstring_view(paths[parent].name)==L"Bip001"||std::wstring_view(paths[parent].name)==L"Bip001 Pelvis");
    };
    const auto owned=[&](unsigned path){
        for(unsigned i=0;i<count;++i)if(particles[i].real&&particles[i].path==path)return true;
        return false;
    };
    const auto only_child=[&](unsigned path,Kind type){
        int child=-1;
        for(unsigned i=path+1;i<path_count;++i)if(paths[i].parent_node==int(path)){
            // A rigid pendant inherits the pouch transform. It has no lever
            // of its own and is not a second moving strap.
            if(type==Kind::Bag&&std::wstring_view(paths[i].name)==L"PRIVATE_Pendant"&&!owned(i)){
                unsigned j=i+1;
                while(j<path_count&&paths[j].parent_node!=int(i))++j;
                if(j==path_count)continue;
            }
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
            if(head_only&&!parent.head_ornament)continue;
            if(!parent.drape_depth)continue;
            if(p.real){
                if(!parent.real||paths[p.path].parent_node!=int(parent.path))continue;
                const auto parent_name=std::wstring_view(paths[parent.path].name);
                if(!same_chain(parent_name,paths[p.path].name,kind(parent_name)))continue;
            }
            p.drape_depth=parent.drape_depth+1;p.cape=parent.cape;p.head_ornament=parent.head_ornament;
            continue;
        }
        if(type==Kind::None||(head_only&&type!=Kind::HeadOrnament))continue;
        int anchor=paths[p.path].parent_node;
        while(anchor>=0&&same_chain(paths[p.path].name,paths[anchor].name,type))anchor=paths[anchor].parent_node;
        if(!eligible_anchor(anchor,type))continue;
        bool has_tip=false;
        for(unsigned j=i+1;j<count;++j)if(particles[j].parent_global==int(i)){
            const auto& child=particles[j];
            if(!child.real||(same_chain(paths[p.path].name,paths[child.path].name,type)&&paths[child.path].parent_node==int(p.path)))has_tip=true;
        }
        if(!has_tip)continue;
        p.drape_depth=1;p.cape=type==Kind::Cape;
        p.head_ornament=type==Kind::HeadOrnament;
        if(p.cape)++roots.capes;
        else if(p.head_ornament)++roots.head_ornaments;
        else ++roots.bags;
        unsigned child=p.path;
        for(int mount=paths[child].parent_node;mount!=anchor;mount=paths[child].parent_node){
            if(owned(unsigned(mount))||only_child(unsigned(mount),type)!=int(child))break;
            mount_child[mount]=int(child);child=unsigned(mount);
        }
    }
    // Short front flaps and belt ornaments sometimes have a lever but no
    // native particles. Admit the entire strip together or leave it alone.
    for(unsigned i=0;i<path_count;++i){
        const Kind type=kind(paths[i].name);
        const int parent=paths[i].parent_node;
        if(type==Kind::None||(head_only&&type!=Kind::HeadOrnament)||!eligible_anchor(parent,type))continue;
        unsigned chain[4]{},length=0;
        int node=int(i);
        while(node>=0&&length<4&&same_chain(paths[i].name,paths[node].name,type)&&!owned(unsigned(node))){
            chain[length++]=unsigned(node);node=only_child(unsigned(node),type);
        }
        if(node!=-1||length<2)continue;
        for(unsigned j=1;j<length;++j)mount_child[chain[j-1]]=int(chain[j]);
        ++roots.unowned_chains;
    }
    return roots;
}
}
