CXX ?= c++
CXXFLAGS ?= -O3 -std=c++17 -Wall -Wextra
.PHONY: test clean
libpfb.so: native.cpp
	$(CXX) $(CXXFLAGS) -shared -fPIC -o $@ $<
test:
	python -m unittest -v
clean:
	rm -f libpfb.so
