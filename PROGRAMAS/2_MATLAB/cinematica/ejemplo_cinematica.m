%% Cinemática directa e inversa del Brazo Robótico de 6 GDL (XK-JS5B)
%  Geometría tomada del ensamblaje de SolidWorks (Ensamblaje3.STEP).
clear; clc; close all
P = parametros_brazo();

%% 1. Comprobación: la postura de SolidWorks debe dar la punta medida en el STEP
[p_sw, ~, psi_sw] = fk_brazo(P.q_solidworks, P);
fprintf('Punta en la postura de SolidWorks: [%.1f %.1f %.1f] mm, pinza a %.1f°\n', p_sw, psi_sw);
fprintf('Punta medida en el STEP:           [-50.2 0.0 897.5] mm\n');
q_sw = ik_brazo(p_sw, psi_sw, 0, P);
fprintf('Inversa de esa punta:              [%.2f %.2f %.2f %.2f %.2f]°\n\n', q_sw);

%% 2. Cinemática inversa de un punto
objetivo = [200, 100, 150];      % [x y z] en mm (dentro del alcance)
psi      = -90;                  % pinza apuntando hacia abajo
[q, ok, todas] = ik_brazo(objetivo, psi, 0, P);
disp('Las 4 soluciones (torre de frente/de espaldas, codo arriba/abajo), en grados:'); disp(todas)
fprintf('Solución elegida: [%.2f %.2f %.2f %.2f %.2f]°  dentro de límites: %d\n', q, ok);
p_vuelta = fk_brazo(q, P);
fprintf('Verificación con la directa: error = %.4f mm\n\n', norm(p_vuelta - objetivo));
figure('Name', 'Cinemática inversa'); dibujar_brazo(q, P, objetivo);

%% 3. Trayectoria recta entre dos puntos (pinza hacia abajo)
A = [260, -100, 100];  B = [260, 100, 100];  n = 40;
Q = zeros(n, 5);
for k = 1:n
    pk = A + (B - A) * (k - 1) / (n - 1);
    Q(k, :) = ik_brazo(pk, -90, 0, P);
end
figure('Name', 'Ángulos de la trayectoria');
plot(1:n, Q(:, 1:4), 'LineWidth', 1.5); grid on
legend('q_1 base', 'q_2 hombro', 'q_3 codo', 'q_4 muñeca', 'Location', 'best');
xlabel('punto de la trayectoria'); ylabel('grados');
writematrix(Q, 'trayectoria_q.csv');           % para Simscape o para el PIC

%% 4. Espacio de trabajo dentro de los límites
N = 6000; rng(1);
qa = P.qmin + rand(N, 5) .* (P.qmax - P.qmin);
W = zeros(N, 3);
for k = 1:N, W(k, :) = fk_brazo(qa(k, :), P); end
figure('Name', 'Espacio de trabajo');
scatter3(W(:,1), W(:,2), W(:,3), 3, W(:,3), 'filled'); axis equal; grid on
xlabel('X [mm]'); ylabel('Y [mm]'); zlabel('Z [mm]'); title('Puntos alcanzables de la punta');
