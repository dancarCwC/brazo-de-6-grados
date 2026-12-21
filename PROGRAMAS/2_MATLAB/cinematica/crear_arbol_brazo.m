function robot = crear_arbol_brazo(P)
%CREAR_ARBOL_BRAZO  Modelo rigidBodyTree (Robotics System Toolbox) del brazo,
%   con la misma geometría y convención de ángulos que fk_brazo / ik_brazo.
%   Configuración en radianes, en fila: [q1 q2 q3 q4 q5].
if nargin < 1, P = parametros_brazo(); end
robot = rigidBodyTree('DataFormat', 'row', 'MaxNumBodies', 6);
nombres = {'torre', 'brazo_grande', 'brazo_pequeno', 'pata', 'pinza'};
ejes    = {[0 0 1], [0 -1 0], [0 -1 0], [0 -1 0], [1 0 0]};   % -Y: ángulo positivo = sube
origen  = {[0 0 0], [0 0 P.d1], [P.a2 0 0], [P.a3 0 0], [0 0 0]};
padre   = robot.BaseName;
for k = 1:5
    b = rigidBody(nombres{k});
    j = rigidBodyJoint(['q' num2str(k)], 'revolute');
    setFixedTransform(j, trvec2tform(origen{k}));
    j.JointAxis = ejes{k};
    j.PositionLimits = deg2rad([P.qmin(k) P.qmax(k)]);
    b.Joint = j;
    addBody(robot, b, padre);
    padre = nombres{k};
end
% Punta de la pinza (TCP)
tcp = rigidBody('punta');
setFixedTransform(tcp.Joint, trvec2tform([P.dt 0 0]));
addBody(robot, tcp, 'pinza');
end
