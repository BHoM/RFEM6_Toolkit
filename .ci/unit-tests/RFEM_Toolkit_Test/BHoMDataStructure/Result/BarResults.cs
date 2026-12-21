/*
 * This file is part of the Buildings and Habitats object Model (BHoM)
 * Copyright (c) 2015 - 2027, the respective contributors. All rights reserved.
 *
 * Each contributor holds copyright over their respective contributions.
 * The project versioning (Git) records all such contribution source information.
 *                                           
 *                                                                              
 * The BHoM is free software: you can redistribute it and/or modify         
 * it under the terms of the GNU Lesser General Public License as published by  
 * the Free Software Foundation, either version 3.0 of the License, or          
 * (at your option) any later version.                                          
 *                                                                              
 * The BHoM is distributed in the hope that it will be useful,              
 * but WITHOUT ANY WARRANTY; without even the implied warranty of               
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the                 
 * GNU Lesser General Public License for more details.                          
 *                                                                            
 * You should have received a copy of the GNU Lesser General Public License     
 * along with this code. If not, see <https://www.gnu.org/licenses/lgpl-3.0.html>.      
 */
using System;
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using BH.Adapter.RFEM6;
using BH.Engine.Base;
using BH.oM.Data.Requests;
using BH.oM.Structure.MaterialFragments;
using BH.Engine.Structure;
using BH.oM.Structure.SectionProperties;
using BH.oM.Geometry;
using BH.oM.Structure.Elements;
using BH.oM.Analytical.Elements;
using BH.oM.Base;
using BH.oM.Structure.Requests;
using BH.oM.Structure.Loads;

namespace RFEM_Toolkit_Test.Elements
{


    [Ignore("RFEM6 v1 adapter does not support structural result pull.")]
    public class BarResultTestClass

    {

        RFEM6Adapter adapter;

        [TearDown]
        public void TearDown()
        {
            RFEM6TestCleanup.WipeModel(adapter);
        }

        [OneTimeSetUp]
        public void InitializeRFEM6Adapter()
        {
            adapter = new RFEM6Adapter(active: true);

        }

        [Test]
        public void ReadResult()
        {
            List<LoadCombination> loadCombList = adapter.Pull(new FilterRequest() { Type = typeof(LoadCombination) }).Select(l => l as LoadCombination).ToList();

            Loadcase loadcase1 = new Loadcase() { Name = "LC1", Nature = LoadNature.Dead, Number = 1 };
            LoadCombination loadCombination = new LoadCombination { Name = "LoadCombination1", Number = 1 };

            BarResultRequest request = new BarResultRequest();

            request.ResultType = BarResultType.BarForce;
            request.DivisionType = DivisionType.EvenlyDistributed;
            request.Divisions = 3;
            request.Cases = new List<Object> { loadCombList.First() };
            //request.Cases = new List<Object> {1};
            request.Modes = new List<string>();
            request.ObjectIds = new List<object> { 1 };
            //request.ObjectIds = new List<object> {1,2,3,4};

            var obj = adapter.Pull(request);

            obj.First();

        }

        [Test]
        public void ReadResult2()
        {
            List<LoadCombination> loadCombList = adapter.Pull(new FilterRequest() { Type = typeof(LoadCombination) }).Select(l => l as LoadCombination).ToList();
            List<LoadCombination> relevantLoadComb = loadCombList.Take(38).ToList();

            BarResultRequest request = new BarResultRequest();

            request.ResultType = BarResultType.BarForce;
            request.DivisionType = DivisionType.EvenlyDistributed;
            request.Divisions = 2;
            request.Cases = new List<Object> {relevantLoadComb.First()};
            request.Modes = new List<string>();
            //request.ObjectIds = new List<object> { 1 };
            //request.ObjectIds = new List<object> {1,2,3,4};

            var obj = adapter.Pull(request);


            var obj_first = obj.First();
        }



    }
}



