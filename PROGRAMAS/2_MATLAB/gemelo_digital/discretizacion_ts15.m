% discretizacion_ts15.m - Tareas 17 y 18 con el modelo confirmado (ensayo del 8/12/2026)
%   G(s) = K wn^2 e^(-td s) / (s^2 + 2 zeta wn s + wn^2),  P(s) = G(s)/s,  Ts = 15 ms
% Requiere Control System Toolbox (tf, ss, c2d, ctrb, obsv).
K = 0.0536; wn = 27; zeta = 0.29; td = 0.074; Ts = 0.015;
sigma = zeta*wn; wd = wn*sqrt(1 - zeta^2); tau = 1/sigma;
fprintf('tau = %.1f ms  ->  %.1f ms <= Ts <= %.1f ms\n', 1e3*tau, 1e3*tau/10, 1e3*tau/4);

% --- tarea 17: forma cerrada (sin retardo) y comprobacion con c2d ---
E = exp(-sigma*Ts); c = cos(wd*Ts); sn = sin(wd*Ts); r = sigma/wd;
num = K*[1 - E*(c + r*sn), E^2 + E*(r*sn - c)];
den = [1, -2*E*c, E^2];
G0  = tf(K*wn^2, [1 2*zeta*wn wn^2]);
G0d = c2d(G0, Ts, 'zoh');
[nd, dd] = tfdata(G0d, 'v');
fprintf('G(z) = (%.6f z + %.6f) / (z^2 %+.6f z %+.6f)\n', num, den(2:3));
fprintf('Diferencia con c2d: %.1e\n', max(abs([nd(2:end) - num, dd - den])));
d = round(td/Ts);                         % 5 muestras = 75 ms
Gd = G0d; Gd.InputDelay = d;
fprintf('Retardo: d = %d muestras;  polos: %s;  G(1) = %.4f\n', d, mat2str(roots(den).', 4), dcgain(G0d));

% --- posicion en espacio de estados (variables de fase) ---
A = [0 1 0; 0 0 1; 0 -wn^2 -2*zeta*wn]; B = [0; 0; K*wn^2]; C = [1 0 0];
sysd = c2d(ss(A, B, C, 0), Ts, 'zoh');
disp('Phi ='), disp(sysd.A), disp('Gamma ='), disp(sysd.B)
Pz = tf(sysd); Pz.InputDelay = d; Pz

% --- tarea 18: candidatos ---
fprintf('\n Ts[ms]  ws/wn  muestras/osc  |z|     d   err_td[ms]\n');
for T = [5 10 15 20 30 50]/1000
    dT = round(td/T);
    fprintf('%6.0f %7.1f %10.1f %9.4f %4d %8.1f\n', 1e3*T, 2*pi/T/wn, 2*pi/wd/T, exp(-sigma*T), dT, 1e3*abs(td - dT*T));
end

% --- rangos (adelanto de ETN-1034) ---
fprintf('\nrango Mc = %d, rango Mo = %d (continuo);  rango Mc = %d, rango Mo = %d (discreto)\n', ...
        rank(ctrb(A,B)), rank(obsv(A,C)), rank(ctrb(sysd.A,sysd.B)), rank(obsv(sysd.A,sysd.C)));
