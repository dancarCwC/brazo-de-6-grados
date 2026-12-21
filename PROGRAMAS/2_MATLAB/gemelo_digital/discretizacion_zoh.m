% discretizacion_zoh.m - Seleccion de Ts y funciones de transferencia discretas (ZOH)
% Laboratorio 5 (Fase 2, ETN-902). Funciona en MATLAB y en GNU Octave sin toolboxes;
% si la Control System Toolbox esta instalada, compara con c2d().
%   G(z) = (1 - z^-1) Z{ G(s)/s }
clear; clc; parametros_base;

% ---------------- 1. Seleccion del periodo de muestreo ----------------
sigma   = zeta*wn;                 % parte real de los polos (1/s)
wd      = wn*sqrt(1 - zeta^2);     % frecuencia amortiguada (rad/s)
tau_dom = 1/sigma;                 % constante de tiempo dominante (envolvente)
tr      = (pi - acos(zeta))/wd;    % tiempo de subida 0-100 %
fprintf('Constante de tiempo dominante  tau = 1/(zeta wn) = %.1f ms\n', 1e3*tau_dom);
fprintf('Intervalo de la guia  tau/10 <= Ts <= tau/4 : %.1f ms a %.1f ms\n', 1e3*tau_dom/10, 1e3*tau_dom/4);
fprintf('Frecuencia amortiguada fd = %.2f Hz;  con Ts = %.0f ms, ws/wd = %.1f\n', wd/2/pi, 1e3*Ts, (2*pi/Ts)/wd);
fprintf('Tiempo de subida tr = %.1f ms = %.1f muestras\n', 1e3*tr, tr/Ts);
fprintf('1er orden: tau/10..tau/4 = %.2f..%.2f ms (no realizable, ver informe)\n\n', 1e3*tau/10, 1e3*tau/4);

% ---------------- 2. G2(z): velocidad, 2do orden (forma cerrada) ----------------
E = exp(-sigma*Ts); c = cos(wd*Ts); s = sin(wd*Ts);
b1 = K*(1 - E*(c + sigma/wd*s));
b2 = K*(E^2 + E*(sigma/wd*s - c));
a1 = -2*E*c;  a2 = E^2;
fprintf('G2(z) = (%.6f z + %.6f) / (z^2 %+.6f z %+.6f)\n', b1, b2, a1, a2);
fprintf('  polos: %s   |z| = %.4f\n', mat2str(roots([1 a1 a2]).', 5), E);
fprintf('  ganancia DC: %.5f (debe ser K = %.4f)\n', (b1+b2)/(1+a1+a2), K);

% ---------------- 3. P2(z): posicion = G2(z) por integrador discreto ----------------
% G2(s)/s^2 = K/s^2 - (2 zeta K/wn)/s + (residuo del par complejo)
% Se calcula con la discretizacion exacta del espacio de estados (equivale a la ZOH)
A = [0 1 0; 0 0 1; 0 -wn^2 -2*zeta*wn]; B = [0;0;K*wn^2]; Cp = [1 0 0];
Phi = expm([A B; zeros(1,4)]*Ts); Ad = Phi(1:3,1:3); Bd = Phi(1:3,4);
denP2 = real(poly(Ad));
numP2 = real(poly(Ad - Bd*Cp)) - denP2;     % Cp adj(zI-Ad) Bd = det(zI-Ad+Bd Cp) - det(zI-Ad)
numP2 = numP2(2:end);
fprintf('\nP2(z) = (%.4e z^2 + %.4e z + %.4e) / (z^3 %+.6f z^2 %+.6f z %+.6f)\n', ...
        numP2(1), numP2(2), numP2(3), denP2(2), denP2(3), denP2(4));

% ---------------- 4. P1(z): posicion, 1er orden con retardo (z modificada) ----------------
% td = Ts + D, D = 10 ms  ->  m = 1 - D/Ts = 1/3  (Ts = 15 ms)
a  = exp(-Ts/tau);  m = 1 - (td - Ts)/Ts;  bm = exp(-m*Ts/tau);  c0 = Ts*m - tau;
n2 = c0 + tau*bm;  n1 = -c0*(1 + a) + Ts - 2*tau*bm;  n0 = c0*a - Ts*a + tau*bm;
fprintf('\nP1(z) = (%.4e z^2 + %.4e z + %.4e) / (z^2 (z - 1)(z - %.5f))\n', K*n2, K*n1, K*n0, a);
fprintf('G1(z) = (%.5f z + %.5f) / (z^2 (z - %.5f))\n', K*(1-bm), K*(bm-a), a);

% ---------------- 5. Verificacion con la Control System Toolbox (si existe) ----------------
if exist('c2d', 'file') && exist('tf', 'file')
  G2d = c2d(tf(G2_num, G2_den), Ts, 'zoh');
  P2d = c2d(tf(P2_num, P2_den), Ts, 'zoh');
  G1d = c2d(tf(G1_num, G1_den, 'InputDelay', td), Ts, 'zoh');
  disp('Verificacion con c2d:'); G2d, P2d, G1d
  figure; step(tf(G2_num, G2_den), G2d, 0.6); grid on; legend('G2(s)', 'G2(z)');
end
