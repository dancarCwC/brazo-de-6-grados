%% Cinemática inversa numérica con Robotics System Toolbox (opcional)
%  Comprueba la solución analítica de ik_brazo con el solver de MATLAB.
clear; clc; close all
P = parametros_brazo();
robot = crear_arbol_brazo(P);

% 1) La postura de SolidWorks debe coincidir con fk_brazo
q_sw = deg2rad(P.q_solidworks);
T = getTransform(robot, q_sw, 'punta');
fprintf('Punta (rigidBodyTree): [%.1f %.1f %.1f] mm\n', T(1:3, 4));
fprintf('Punta (fk_brazo):      [%.1f %.1f %.1f] mm\n\n', fk_brazo(P.q_solidworks, P));

% 2) Cinemática inversa numérica sólo de posición (5 ejes no fijan toda la orientación)
ik = inverseKinematics('RigidBodyTree', robot);
objetivo = [200 100 150];
pesos = [0 0 0 1 1 1];                       % [orientación  posición]
[q_num, info] = ik('punta', trvec2tform(objetivo), pesos, q_sw);
fprintf('Numérica:  [%s]°   estado: %s\n', num2str(rad2deg(q_num), '%8.2f'), info.Status);
fprintf('Analítica: [%s]°\n', num2str(ik_brazo(objetivo, -90, 0, P), '%8.2f'));

figure; show(robot, q_num, 'Frames', 'off', 'PreservePlot', false); hold on
plot3(objetivo(1), objetivo(2), objetivo(3), 'gx', 'MarkerSize', 14, 'LineWidth', 2);
axis([-700 700 -700 700 0 1000]); title('Cinemática inversa numérica');
