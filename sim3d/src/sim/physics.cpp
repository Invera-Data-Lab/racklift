#include "sim/physics.hpp"

#include <algorithm>
#include <cmath>
#include <cstdarg>
#include <cstdio>

#include <Jolt/Jolt.h>
#include <Jolt/Core/Factory.h>
#include <Jolt/Core/JobSystemSingleThreaded.h>
#include <Jolt/Core/TempAllocator.h>
#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include <Jolt/Physics/Collision/Shape/BoxShape.h>
#include <Jolt/Physics/Constraints/FixedConstraint.h>
#include <Jolt/Physics/Constraints/SliderConstraint.h>
#include <Jolt/Physics/PhysicsSettings.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include <Jolt/RegisterTypes.h>

namespace rl::sim {

namespace {

namespace Layers {
constexpr JPH::ObjectLayer STATIC = 0, MOVING = 1;
}

// nothing collides: the robot is carried by constraints only (see physics.hpp)
class BPLayers final : public JPH::BroadPhaseLayerInterface {
public:
    JPH::uint GetNumBroadPhaseLayers() const override { return 2; }
    JPH::BroadPhaseLayer GetBroadPhaseLayer(JPH::ObjectLayer l) const override { return JPH::BroadPhaseLayer(l == Layers::STATIC ? 0 : 1); }
#if defined(JPH_EXTERNAL_PROFILE) || defined(JPH_PROFILE_ENABLED)
    const char* GetBroadPhaseLayerName(JPH::BroadPhaseLayer l) const override { return l.GetValue() ? "moving" : "static"; }
#endif
};
class NoObjVsBP final : public JPH::ObjectVsBroadPhaseLayerFilter {
public:
    bool ShouldCollide(JPH::ObjectLayer, JPH::BroadPhaseLayer) const override { return false; }
};
class NoPairs final : public JPH::ObjectLayerPairFilter {
public:
    bool ShouldCollide(JPH::ObjectLayer, JPH::ObjectLayer) const override { return false; }
};

void jolt_trace(const char* f, ...) {
    va_list a;
    va_start(a, f);
    std::vfprintf(stderr, f, a);
    va_end(a);
    std::fputc('\n', stderr);
}

void jolt_init_once() {
    static bool done = false;
    if (done) return;
    JPH::RegisterDefaultAllocator();
    JPH::Trace = jolt_trace;
    JPH::Factory::sInstance = new JPH::Factory();
    JPH::RegisterTypes();
    done = true;
}

constexpr double MM = 0.001;

}  // namespace

struct Physics::Impl {
    Setup s;
    BPLayers bp;
    NoObjVsBP ovb;
    NoPairs pairs;
    JPH::PhysicsSystem sys;
    std::unique_ptr<JPH::TempAllocatorImpl> temp;
    std::unique_ptr<JPH::JobSystemSingleThreaded> jobs;
    JPH::Body* robot = nullptr;
    JPH::Body* tines = nullptr;
    JPH::Body* load = nullptr;
    JPH::Ref<JPH::SliderConstraint> rail, fork;
    JPH::Ref<JPH::FixedConstraint> load_fix;
    bool horiz = false, attached = false;
    double last_dt = 1.0 / 500.0;

    JPH::Body* make_box(double x, double y, double z, double half_m, double kg) {
        JPH::BodyCreationSettings b(new JPH::BoxShape(JPH::Vec3::sReplicate(float(half_m))), JPH::RVec3(x, y, z),
                                    JPH::Quat::sIdentity(), JPH::EMotionType::Dynamic, Layers::MOVING);
        b.mOverrideMassProperties = JPH::EOverrideMassProperties::CalculateInertia;
        b.mMassPropertiesOverride.mMass = float(std::max(kg, 1e-3));
        b.mAllowSleeping = false;
        b.mLinearDamping = 0.0f;
        b.mAngularDamping = 0.0f;
        JPH::Body* body = sys.GetBodyInterface().CreateBody(b);
        sys.GetBodyInterface().AddBody(body->GetID(), JPH::EActivation::Activate);
        return body;
    }

    void build_rail() {
        if (rail) sys.RemoveConstraint(rail);
        JPH::SliderConstraintSettings c;
        c.mAutoDetectPoint = true;
        c.SetSliderAxis(horiz ? JPH::Vec3::sAxisX() : JPH::Vec3::sAxisZ());
        const JPH::RVec3 p = robot->GetPosition();
        const double cur = horiz ? p.GetX() : p.GetZ();
        const double max = (horiz ? s.x_max_mm : s.z_max_mm) * MM;
        c.mLimitsMin = float(-cur - 0.0005);                  // hard end stops of the rail, relative to now
        c.mLimitsMax = float(max - cur + 0.0005);
        c.mMotorSettings = JPH::MotorSettings(25.0f, 1.0f);
        c.mMotorSettings.SetForceLimit(float(s.hold_force_n));
        rail = static_cast<JPH::SliderConstraint*>(c.Create(JPH::Body::sFixedToWorld, *robot));
        sys.AddConstraint(rail);
        rail->SetMotorState(JPH::EMotorState::Position);
        rail->SetTargetPosition(0.0f);
        sys.GetBodyInterface().SetLinearVelocity(robot->GetID(), JPH::Vec3::sZero());
    }

    void fix_load(JPH::Body& a) {
        if (load_fix) sys.RemoveConstraint(load_fix);
        JPH::FixedConstraintSettings f;
        f.mAutoDetectPoint = true;
        load_fix = static_cast<JPH::FixedConstraint*>(f.Create(a, *load));
        sys.AddConstraint(load_fix);
    }
};

Physics::Physics(const Setup& s) : d_(std::make_unique<Impl>()) {
    jolt_init_once();
    d_->s = s;
    d_->temp = std::make_unique<JPH::TempAllocatorImpl>(8 * 1024 * 1024);
    d_->jobs = std::make_unique<JPH::JobSystemSingleThreaded>(JPH::cMaxPhysicsJobs);
    d_->sys.Init(64, 0, 64, 64, d_->bp, d_->ovb, d_->pairs);
    d_->sys.SetGravity(JPH::Vec3(0.0f, 0.0f, -9.81f));
    JPH::PhysicsSettings ps = d_->sys.GetPhysicsSettings();
    ps.mNumVelocitySteps = 20;
    ps.mNumPositionSteps = 4;
    d_->sys.SetPhysicsSettings(ps);

    const double x = s.start_x_mm * MM, z = s.start_z_mm * MM;
    d_->robot = d_->make_box(x, 0.0, z, 0.10, s.robot_kg);
    d_->tines = d_->make_box(x, 0.0, z, 0.03, s.tines_kg);
    d_->load = d_->make_box(s.load_x_mm * MM, s.load_y_mm * MM, s.load_z_mm * MM, 0.05, s.payload_kg);
    d_->build_rail();

    JPH::SliderConstraintSettings f;
    f.mAutoDetectPoint = true;
    f.SetSliderAxis(JPH::Vec3::sAxisY());
    f.mLimitsMin = -0.0005f;
    f.mLimitsMax = float(s.fork_reach_mm * MM + 0.0005);
    f.mMotorSettings = JPH::MotorSettings(30.0f, 1.0f);
    f.mMotorSettings.SetForceLimit(float(s.fork_force_n));
    d_->fork = static_cast<JPH::SliderConstraint*>(f.Create(*d_->robot, *d_->tines));
    d_->sys.AddConstraint(d_->fork);
    d_->fork->SetMotorState(JPH::EMotorState::Velocity);
    d_->fork->SetTargetVelocity(0.0f);

    d_->fix_load(JPH::Body::sFixedToWorld);
}

Physics::~Physics() {
    auto& bi = d_->sys.GetBodyInterface();
    if (d_->load_fix) d_->sys.RemoveConstraint(d_->load_fix);
    if (d_->fork) d_->sys.RemoveConstraint(d_->fork);
    if (d_->rail) d_->sys.RemoveConstraint(d_->rail);
    for (JPH::Body* b : {d_->robot, d_->tines, d_->load}) {
        bi.RemoveBody(b->GetID());
        bi.DestroyBody(b->GetID());
    }
}

void Physics::set_axis(bool horizontal) {
    if (horizontal == d_->horiz) return;
    d_->horiz = horizontal;
    d_->build_rail();
}

void Physics::drive_velocity(double v_mm_s, double force_limit_n) {
    d_->rail->GetMotorSettings().SetForceLimit(float(std::max(0.0, force_limit_n)));
    d_->rail->SetMotorState(JPH::EMotorState::Velocity);
    d_->rail->SetTargetVelocity(float(v_mm_s * MM));
}

void Physics::drive_hold() {
    if (d_->rail->GetMotorState() != JPH::EMotorState::Position) {
        d_->rail->SetTargetPosition(d_->rail->GetCurrentPosition());
        d_->rail->SetMotorState(JPH::EMotorState::Position);
    }
    d_->rail->GetMotorSettings().SetForceLimit(float(d_->s.hold_force_n));
}

void Physics::drive_free() { d_->rail->SetMotorState(JPH::EMotorState::Off); }

void Physics::fork_force_limit(double n) { d_->fork->GetMotorSettings().SetForceLimit(float(std::max(0.0, n))); }

void Physics::fork_velocity(double mm_s) { d_->fork->SetTargetVelocity(float(mm_s * MM)); }

void Physics::attach_load() {
    if (d_->attached) return;
    d_->fix_load(*d_->tines);
    d_->attached = true;
}

void Physics::rest_load(double x_mm, double y_mm, double z_mm) {
    auto& bi = d_->sys.GetBodyInterface();
    bi.SetPositionAndRotation(d_->load->GetID(), JPH::RVec3(x_mm * MM, y_mm * MM, z_mm * MM), JPH::Quat::sIdentity(),
                              JPH::EActivation::Activate);
    bi.SetLinearVelocity(d_->load->GetID(), JPH::Vec3::sZero());
    d_->fix_load(JPH::Body::sFixedToWorld);
    d_->attached = false;
}

void Physics::step(double dt) {
    d_->last_dt = dt;
    d_->sys.Update(float(dt), 1, d_->temp.get(), d_->jobs.get());
}

double Physics::robot_x_mm() const { return d_->robot->GetPosition().GetX() / MM; }
double Physics::robot_z_mm() const { return d_->robot->GetPosition().GetZ() / MM; }
double Physics::robot_speed_mm_s() const {
    JPH::Vec3 v = d_->robot->GetLinearVelocity();
    return (d_->horiz ? v.GetX() : v.GetZ()) / MM;
}
double Physics::fork_mm() const { return d_->fork->GetCurrentPosition() / MM; }
double Physics::drive_force_n() const { return d_->rail->GetTotalLambdaMotor() / d_->last_dt; }
double Physics::fork_force_n() const { return d_->fork->GetTotalLambdaMotor() / d_->last_dt; }
bool Physics::load_attached() const { return d_->attached; }
bool Physics::horizontal() const { return d_->horiz; }

}  // namespace rl::sim
